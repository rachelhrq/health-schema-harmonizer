"""The weighted schema-alignment graph.

Cross-survey alignment is bipartite. Partition U holds :class:`~harmonizer.models.SurveyVariable` nodes, partition V holds
:class:`~harmonizer.models.HealthConstruct` nodes, and every edge is a U->V
:class:`~harmonizer.models.AlignmentEdge`. Two adjacency dictionaries are kept so that both
"which constructs does this variable measure?" and "which variables measure this construct?"
are answered without scanning, which is what makes a crosswalk a local neighbourhood walk
instead of an all-pairs comparison.

Two further edge classes sit beside the alignment edges. A
:class:`~harmonizer.models.DerivationEdge` runs construct -> construct, directed, for
conversions that only work one way. A :class:`~harmonizer.models.LineageEdge` runs from a
variable to its successor in the next wave of the same survey.
"""
from __future__ import annotations

from typing import Any, Iterator

from .models import (
    AlignmentEdge,
    BipartiteViolationError,
    DerivationEdge,
    HealthConstruct,
    LineageEdge,
    SurveyVariable,
)


class SchemaAlignmentGraph:
    """Bipartite graph of survey variables and canonical health constructs.

    Invariants:
        * Alignment is strictly bipartite: every alignment edge runs from a ``SurveyVariable``
          to a ``HealthConstruct``. :meth:`connect` raises :class:`BipartiteViolationError`
          on a U->U or V->V pair, which is the structural half of the spec's falsification
          line.
        * Variable-to-variable edges exist only as :class:`LineageEdge` within one survey,
          added through :meth:`add_lineage`; every cross-survey link goes through a construct.
        * Derivation edges connect constructs only, and are directed.
        * Node identity is by ``uid``: re-adding a variable with the same ``uid`` keeps the
          first node object, so metadata drift never splits one variable into two nodes.
        * ``var_to_constructs`` and ``construct_to_vars`` always hold the same edge objects;
          an edge is appended to both or to neither.
    """

    def __init__(self) -> None:
        self._variables: dict[str, SurveyVariable] = {}
        self._constructs: dict[str, HealthConstruct] = {}
        self.var_to_constructs: dict[str, list[AlignmentEdge]] = {}
        self.construct_to_vars: dict[str, list[AlignmentEdge]] = {}
        self._lineage_from: dict[str, list[LineageEdge]] = {}
        self._lineage_to: dict[str, list[LineageEdge]] = {}
        self._derivations_from: dict[str, list[DerivationEdge]] = {}

    # -- node registration -------------------------------------------------
    def add_variable(self, variable: SurveyVariable) -> SurveyVariable:
        """Register ``variable`` and return the canonical node for its uid."""
        existing = self._variables.setdefault(variable.uid, variable)
        self.var_to_constructs.setdefault(variable.uid, [])
        return existing

    def add_construct(self, construct: HealthConstruct) -> HealthConstruct:
        """Register ``construct`` and return the canonical node for its id."""
        existing = self._constructs.setdefault(construct.construct_id, construct)
        self.construct_to_vars.setdefault(construct.construct_id, [])
        return existing

    # -- edges -------------------------------------------------------------
    def add_edge(self, edge: AlignmentEdge) -> AlignmentEdge:
        """Add a U->V alignment edge, registering any nodes it mentions."""
        for v in edge.source_vars:
            self.add_variable(v)
        self.add_construct(edge.construct)
        for v in edge.source_vars:
            self.var_to_constructs[v.uid].append(edge)
        self.construct_to_vars[edge.construct.construct_id].append(edge)
        return edge

    def add_lineage(self, edge: LineageEdge) -> LineageEdge:
        """Add a successor link between two waves of one survey variable, registering both."""
        source = self.add_variable(edge.source)
        target = self.add_variable(edge.target)
        self._lineage_from.setdefault(source.uid, []).append(edge)
        self._lineage_to.setdefault(target.uid, []).append(edge)
        return edge

    def add_derivation(self, edge: DerivationEdge) -> DerivationEdge:
        """Add a directed construct -> construct conversion, registering both constructs."""
        self.add_construct(edge.source)
        self.add_construct(edge.target)
        self._derivations_from.setdefault(edge.source.construct_id, []).append(edge)
        return edge

    def connect(self, source_uid: str, target_uid: str, confidence: float,
                notes: str = "", recode_fn=None, kind: str = "exact") -> AlignmentEdge:
        """Connect two registered nodes by uid, enforcing bipartiteness.

        Raises:
            BipartiteViolationError: if both uids name variables, or both name constructs.
            KeyError: if either uid is unknown.
        """
        src_is_var = source_uid in self._variables
        dst_is_var = target_uid in self._variables
        src_is_con = source_uid in self._constructs
        dst_is_con = target_uid in self._constructs
        if not (src_is_var or src_is_con):
            raise KeyError(source_uid)
        if not (dst_is_var or dst_is_con):
            raise KeyError(target_uid)
        if src_is_var and dst_is_var:
            raise BipartiteViolationError(
                f"{source_uid} -> {target_uid}: a variable may not link directly to a "
                "variable; cross-survey links must pass through a HealthConstruct")
        if src_is_con and dst_is_con:
            raise BipartiteViolationError(
                f"{source_uid} -> {target_uid}: constructs may not link to constructs")
        if src_is_con:
            raise BipartiteViolationError(
                f"{source_uid} -> {target_uid}: edges are directed from variable to construct")
        return self.add_edge(AlignmentEdge(
            (self._variables[source_uid],), self._constructs[target_uid],
            confidence, notes, recode_fn or (lambda row: None), kind))

    # -- queries -----------------------------------------------------------
    def edges_from_variable(self, uid: str) -> list[AlignmentEdge]:
        return list(self.var_to_constructs.get(uid, []))

    def edges_from_construct(self, construct_id: str) -> list[AlignmentEdge]:
        return list(self.construct_to_vars.get(construct_id, []))

    def lineage_from(self, uid: str) -> list[LineageEdge]:
        """Links from ``uid`` to its successors in later waves."""
        return list(self._lineage_from.get(uid, []))

    def lineage_to(self, uid: str) -> list[LineageEdge]:
        """Links from earlier waves into ``uid``."""
        return list(self._lineage_to.get(uid, []))

    def derivations_from(self, construct_id: str) -> list[DerivationEdge]:
        return list(self._derivations_from.get(construct_id, []))

    def constructs_for(self, uid: str) -> list[HealthConstruct]:
        seen: dict[str, HealthConstruct] = {}
        for e in self.edges_from_variable(uid):
            seen.setdefault(e.construct.construct_id, e.construct)
        return list(seen.values())

    def variables_for(self, construct_id: str, survey: str | None = None,
                      min_confidence: float = 0.0) -> list[SurveyVariable]:
        """Distinct source variables measuring ``construct_id``, in insertion order."""
        out: dict[str, SurveyVariable] = {}
        for e in self.edges_from_construct(construct_id):
            if e.confidence < min_confidence:
                continue
            for v in e.source_vars:
                if survey is None or v.survey == survey:
                    out.setdefault(v.uid, v)
        return list(out.values())

    def surveys(self) -> tuple[str, ...]:
        """Surveys present in the graph, in a stable order."""
        from .models import SURVEYS
        present = {v.survey for v in self._variables.values()}
        return tuple(s for s in SURVEYS if s in present)

    @property
    def variables(self) -> dict[str, SurveyVariable]:
        return dict(self._variables)

    @property
    def constructs(self) -> dict[str, HealthConstruct]:
        return dict(self._constructs)

    def is_variable(self, uid: str) -> bool:
        return uid in self._variables

    # -- container protocol ------------------------------------------------
    def __len__(self) -> int:
        return len(self._variables) + len(self._constructs)

    def __contains__(self, uid: object) -> bool:
        return uid in self._variables or uid in self._constructs

    def __getitem__(self, uid: str) -> Any:
        if uid in self._variables:
            return self._variables[uid]
        if uid in self._constructs:
            return self._constructs[uid]
        raise KeyError(uid)

    def __iter__(self) -> Iterator[Any]:
        yield from self._variables.values()
        yield from self._constructs.values()

    def __repr__(self) -> str:
        n_edges = sum(len(v) for v in self.construct_to_vars.values())
        return (f"SchemaAlignmentGraph({len(self._variables)} variables, "
                f"{len(self._constructs)} constructs, {n_edges} edges)")
