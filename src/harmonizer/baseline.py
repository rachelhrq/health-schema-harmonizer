"""The alternative design from SPEC section 3.2, implemented so it can be measured.

A pairwise mapping table stores one dictionary per ordered survey pair, mapping a source
variable code directly to a target variable code. It is the design most people reach for
first, it is O(1) to look up, and it is genuinely sufficient when every pair has been written
down. This module builds the most favourable version of it - derived automatically from the
same graph, so it is not a straw man - and the tests then show the two places it gives way.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .graph import SchemaAlignmentGraph


@dataclass
class PairwiseMappingTable:
    """``{(source_survey, target_survey): {source_code: [(target_uid, confidence, construct)]}}``.

    Invariant: every entry was derived from one construct shared by both surveys. Nothing is
    inferred transitively, which is exactly the limitation being measured.
    """

    tables: dict[tuple[str, str], dict[str, list[tuple[str, float, str]]]] = field(
        default_factory=dict)

    @classmethod
    def from_graph(cls, graph: SchemaAlignmentGraph) -> "PairwiseMappingTable":
        """Author every pairwise rule that a direct, shared-construct reading would produce."""
        table = cls()
        for construct_id in graph.constructs:
            edges = graph.edges_from_construct(construct_id)
            for src_edge in edges:
                for dst_edge in edges:
                    if src_edge.survey == dst_edge.survey:
                        continue
                    key = (src_edge.survey, dst_edge.survey)
                    bucket = table.tables.setdefault(key, {})
                    conf = src_edge.confidence * dst_edge.confidence
                    for sv in src_edge.source_vars:
                        entries = bucket.setdefault(sv.code, [])
                        for dv in dst_edge.source_vars:
                            entries.append((dv.uid, conf, construct_id))
        return table

    def lookup(self, source_uid: str, target_survey: str,
               construct: str | None = None) -> list[tuple[str, float]]:
        """Best confidence per target variable, or ``[]`` when no rule was authored."""
        survey, _, code = source_uid.partition(":")
        entries = self.tables.get((survey, target_survey), {}).get(code, [])
        best: dict[str, float] = {}
        for uid, conf, cid in entries:
            if construct is not None and cid != construct:
                continue
            best[uid] = max(best.get(uid, 0.0), conf)
        return sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))

    @property
    def n_tables(self) -> int:
        return len(self.tables)

    @property
    def n_rules(self) -> int:
        return sum(len(entries) for t in self.tables.values() for entries in t.values())


def rule_counts(surveys: tuple[int, ...] = (3, 4, 5, 10),
                variables_per_survey: int = 12) -> dict[int, dict[str, int]]:
    """Authoring cost of each design as the number of surveys grows.

    The bipartite graph needs one edge per variable, so adding a survey costs
    ``O(|U_new|)``. The pairwise design needs a table for every ordered pair, so it costs
    ``S(S-1)`` tables and a rule for every pair of variables that share a construct.
    """
    out: dict[int, dict[str, int]] = {}
    for s in surveys:
        out[s] = {
            "surveys": s,
            "pairwise_tables": s * (s - 1),
            "pairwise_rules": s * (s - 1) * variables_per_survey,
            "graph_edges": s * variables_per_survey,
        }
    return out


class FlatConstructIndex:
    """The realistic rival design: ``construct -> survey -> variables`` in plain dictionaries.

    Built from the same graph, it needs one entry per variable, so it scales as the graph does
    and answers a direct lookup in O(1) dictionary hops. What it cannot do is follow a chain:
    it knows nothing about derivations between constructs, bridges through a third survey, or
    lineage across waves. :func:`harmonizer.share.graph_only_share` measures how often that
    matters.

    Invariant: ``lookup`` only ever returns variables that share a construct with the source.
    """

    def __init__(self) -> None:
        self._by_construct: dict[str, dict[str, set[str]]] = {}
        self._constructs_of: dict[str, set[str]] = {}

    @classmethod
    def from_graph(cls, graph: SchemaAlignmentGraph) -> "FlatConstructIndex":
        index = cls()
        for construct_id in graph.constructs:
            for edge in graph.edges_from_construct(construct_id):
                for var in edge.source_vars:
                    index._by_construct.setdefault(construct_id, {}).setdefault(
                        var.survey, set()).add(var.uid)
                    index._constructs_of.setdefault(var.uid, set()).add(construct_id)
        return index

    def lookup(self, source_uid: str, target_survey: str) -> list[str]:
        """Variables in ``target_survey`` measuring any construct the source measures."""
        if source_uid.split(":")[0] == target_survey:
            return []
        found: set[str] = set()
        for construct_id in self._constructs_of.get(source_uid, ()):
            found |= self._by_construct[construct_id].get(target_survey, set())
        found.discard(source_uid)
        return sorted(found)
