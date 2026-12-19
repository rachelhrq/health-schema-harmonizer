"""Best-first (Dijkstra) crosswalk search over the alignment graph.

Three kinds of edge can appear on a route: alignment edges (variable <-> construct),
derivation edges (construct -> construct, directed) and lineage edges (a variable to its
successor in a later wave of the same survey, walked backward only when marked reversible).
Alignment and derivation edges spend the ``max_hops`` budget; lineage edges spend a separate
``max_lineage`` budget so that following a variable across four waves never exhausts the
budget for crossing surveys.

With alignment edges only, a crosswalk is a path that alternates partitions:
``source variable -> construct -> target variable`` for a direct match, and
``source -> construct -> bridging variable -> construct -> target`` when no construct is
shared by both surveys. Path quality is the product of the edge confidences, so the search
maximises :math:`\\prod w_i`. Because every :math:`w_i \\in (0, 1]`, taking
:math:`-\\ln w_i \\ge 0` turns the product into an additive, non-negative cost and Dijkstra's
optimality argument applies unchanged: the first time a node is finalised, no cheaper route to
it exists.

Edges are *stored* only as variable -> construct, which is the bipartite invariant the graph
enforces. Traversal walks them in both directions; that is what lets one construct hand a path
from one survey's variable to another's without ever creating a variable-to-variable edge.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

from .graph import SchemaAlignmentGraph
from .models import (
    BASE_WAVE,
    SURVEYS,
    WAVES,
    AlignmentEdge,
    DerivationEdge,
    LineageEdge,
    SurveyVariable,
    UnknownNodeError,
)


@dataclass(frozen=True)
class CrosswalkPath:
    """One resolved route from a source variable to a target variable.

    Invariants:
        * ``node_uids`` starts and ends at a variable and has ``len(edges) + 1`` entries.
        * ``confidence`` equals the product of ``edges`` confidences.
        * ``hops`` counts alignment and derivation edges only; lineage steps are counted
          separately by ``lineage_steps``.
    """

    source: SurveyVariable
    target: SurveyVariable
    node_uids: tuple[str, ...]
    edges: tuple[AlignmentEdge | DerivationEdge | LineageEdge, ...]
    confidence: float

    @property
    def alignment_hops(self) -> int:
        return sum(isinstance(e, AlignmentEdge) for e in self.edges)

    @property
    def derivation_steps(self) -> int:
        return sum(isinstance(e, DerivationEdge) for e in self.edges)

    @property
    def lineage_steps(self) -> int:
        return sum(isinstance(e, LineageEdge) for e in self.edges)

    @property
    def hops(self) -> int:
        return self.alignment_hops + self.derivation_steps

    @property
    def is_direct(self) -> bool:
        """True when one shared construct links both surveys and nothing else was needed."""
        return self.hops == 2 and self.derivation_steps == 0 and self.lineage_steps == 0

    @property
    def is_proxy(self) -> bool:
        """True when any alignment edge is a proxy or the route bridges through a third survey."""
        return any(isinstance(e, AlignmentEdge) and e.kind == "proxy"
                   for e in self.edges) or self.alignment_hops > 2

    @property
    def is_composite(self) -> bool:
        return any(isinstance(e, AlignmentEdge) and e.is_composite for e in self.edges)

    @property
    def constructs(self) -> tuple[str, ...]:
        """Construct ids on the route, in order, without repeats."""
        out: list[str] = []
        for e in self.edges:
            ids = ((e.construct.construct_id,) if isinstance(e, AlignmentEdge)
                   else (e.source.construct_id, e.target.construct_id)
                   if isinstance(e, DerivationEdge) else ())
            for cid in ids:
                if cid not in out:
                    out.append(cid)
        return tuple(out)

    @property
    def unit_mismatch(self) -> bool:
        """True when source and target are not measured on the same unit of analysis."""
        return self.source.unit_of_analysis != self.target.unit_of_analysis

    def describe(self) -> str:
        return " -> ".join(self.node_uids) + f"  (w={self.confidence:.3f})"


def _neighbours(graph: SchemaAlignmentGraph, uid: str):
    """Yield ``(next_uid, edge)`` for every edge that may be walked from ``uid``."""
    if graph.is_variable(uid):
        for e in graph.edges_from_variable(uid):
            yield e.construct.construct_id, e
        for e in graph.lineage_from(uid):
            yield e.target.uid, e
        for e in graph.lineage_to(uid):
            if e.reversible:
                yield e.source.uid, e
    else:
        for e in graph.edges_from_construct(uid):
            for v in e.source_vars:
                yield v.uid, e
        for e in graph.derivations_from(uid):
            yield e.target.construct_id, e


def find_crosswalk(graph: SchemaAlignmentGraph, source_uid: str, target_survey: str,
                   min_confidence: float = 0.0, max_hops: int = 4,
                   target_wave: int | None = None,
                   max_lineage: int = 4) -> list[CrosswalkPath]:
    """Return every reachable variable in ``target_survey``, best path first.

    Args:
        source_uid: a registered variable uid such as ``"PSID:ER84931"``.
        target_survey: one of :data:`~harmonizer.models.SURVEYS`.
        min_confidence: edges weaker than this are not traversed, so raising the threshold
            prunes proxy bridges before it prunes exact alignments.
        max_hops: maximum alignment plus derivation edges; 2 is a direct crosswalk, 4 allows
            one bridge.
        target_wave: only variables from this wave are returned; ``None`` means the base
            wave, which keeps every v1 call unchanged.
        max_lineage: maximum lineage edges on a route.

    Returns:
        Paths sorted by descending confidence, then by target uid for stability. Empty when
        the target is unreachable; :func:`diagnose` explains why.

    Raises:
        UnknownNodeError: ``source_uid`` is not a variable in the graph.
        ValueError: ``target_survey`` is not a known survey.
    """
    if target_survey not in SURVEYS:
        raise ValueError(f"unknown survey {target_survey!r}; expected one of {SURVEYS}")
    if not graph.is_variable(source_uid):
        raise UnknownNodeError(source_uid, "expected a registered survey variable")
    wanted_wave = BASE_WAVE if target_wave is None else target_wave
    if wanted_wave not in WAVES:
        raise ValueError(f"unknown wave {wanted_wave!r}; expected one of {WAVES}")

    # cost = -ln(confidence) >= 0. The state carries both budgets, so a route that is optimal
    # under the hop limits is never discarded for a cheaper one that spent the budget.
    State = tuple[str, int, int]
    start: State = (source_uid, 0, 0)
    dist: dict[State, float] = {start: 0.0}
    prev: dict[State, tuple[State, object]] = {}
    queue: list[tuple[float, str, int, int]] = [(0.0, source_uid, 0, 0)]
    finalised: set[State] = set()

    while queue:
        cost, uid, hops, lin = heapq.heappop(queue)
        state = (uid, hops, lin)
        if state in finalised:
            continue
        finalised.add(state)
        for nxt, edge in _neighbours(graph, uid):
            if edge.confidence < min_confidence:
                continue
            is_lineage = isinstance(edge, LineageEdge)
            nxt_state = (nxt, hops + (0 if is_lineage else 1), lin + (1 if is_lineage else 0))
            if nxt_state[1] > max_hops or nxt_state[2] > max_lineage:
                continue
            nxt_cost = cost - math.log(edge.confidence)
            if nxt_cost < dist.get(nxt_state, math.inf) - 1e-12:
                dist[nxt_state] = nxt_cost
                prev[nxt_state] = (state, edge)
                heapq.heappush(queue, (nxt_cost, nxt, nxt_state[1], nxt_state[2]))

    best: dict[str, tuple[float, State]] = {}
    # Ties go to the state with fewer hops, then fewer lineage steps, so a zero-cost cycle
    # can never make a direct route look like a longer one.
    for state, cost in sorted(dist.items(), key=lambda kv: (kv[0][1], kv[0][2])):
        uid = state[0]
        if uid == source_uid or not graph.is_variable(uid):
            continue
        var = graph[uid]
        if var.survey != target_survey or var.wave != wanted_wave:
            continue
        if uid not in best or cost < best[uid][0] - 1e-12:
            best[uid] = (cost, state)

    paths = [_rebuild(graph, source_uid, state, prev) for _, state in best.values()]
    paths.sort(key=lambda p: (-p.confidence, p.target.uid))
    return paths


def find_all(graph: SchemaAlignmentGraph, source_uid: str, min_confidence: float = 0.0,
             max_hops: int = 4, waves=(BASE_WAVE,),
             max_lineage: int = 4) -> list[CrosswalkPath]:
    """Every variable reachable from ``source_uid`` in any survey, best path first.

    Includes related items in the source's own survey; never the source itself.
    """
    paths = [p for survey in graph.surveys() for wave in waves
             for p in find_crosswalk(graph, source_uid, survey, min_confidence, max_hops,
                                     wave, max_lineage)]
    return sorted(paths, key=lambda p: (-p.confidence, p.target.uid))


def _rebuild(graph: SchemaAlignmentGraph, source_uid: str, state: tuple[str, int, int],
             prev: dict) -> CrosswalkPath:
    uids: list[str] = [state[0]]
    edges: list = []
    cur = state
    while cur in prev:
        cur, edge = prev[cur]
        uids.append(cur[0])
        edges.append(edge)
    uids.reverse()
    edges.reverse()
    confidence = 1.0
    for e in edges:
        confidence *= e.confidence
    return CrosswalkPath(graph[source_uid], graph[uids[-1]], tuple(uids),
                         tuple(edges), confidence)


def diagnose(graph: SchemaAlignmentGraph, source_uid: str, target_survey: str,
             min_confidence: float = 0.0, max_hops: int = 4,
             target_wave: int | None = None, max_lineage: int = 4) -> str:
    """Explain in one sentence why a crosswalk search returned nothing (or what it found)."""
    paths = find_crosswalk(graph, source_uid, target_survey, min_confidence, max_hops,
                           target_wave, max_lineage)
    if paths:
        return (f"{len(paths)} path(s); best {paths[0].describe()}")
    reachable = [c.construct_id for c in graph.constructs_for(source_uid)]
    has_lineage = bool(graph.lineage_from(source_uid) or graph.lineage_to(source_uid))
    if not reachable and not has_lineage:
        return f"no path: {source_uid} measures no construct in this graph."
    if not reachable:
        return (f"no path: {source_uid} measures no construct directly and its lineage "
                f"links do not reach {target_survey} within {max_lineage} lineage steps.")
    wanted = BASE_WAVE if target_wave is None else target_wave
    if min_confidence > 0.0 and find_crosswalk(graph, source_uid, target_survey, 0.0,
                                               max_hops, target_wave, max_lineage):
        return (f"no path: routes exist but every one is below the confidence threshold "
                f"{min_confidence}.")
    if find_crosswalk(graph, source_uid, target_survey, 0.0, max(max_hops, 8),
                      target_wave, max(max_lineage, 8)):
        return (f"no path within {max_hops} hops and {max_lineage} lineage steps; a longer "
                f"route to {target_survey} exists, so raise the hop limit.")
    other = [w for w in WAVES if w != wanted and find_crosswalk(
        graph, source_uid, target_survey, 0.0, max(max_hops, 8), w, max(max_lineage, 8))]
    if other:
        return (f"no path to {target_survey} in {wanted}, but it is reachable in "
                f"{', '.join(map(str, other))}; try one of those waves.")
    covered = [c for c in reachable if graph.variables_for(c, survey=target_survey)]
    if covered:
        return (f"no path: constructs {covered} reach {target_survey} but every route is "
                f"below the confidence threshold {min_confidence}.")
    return (f"no path: {source_uid} measures {reachable}, and no variable in {target_survey} "
            f"measures any of those constructs, or anything derived from them, within "
            f"{max_hops} hops. {target_survey} appears to have a genuine blind spot here.")
