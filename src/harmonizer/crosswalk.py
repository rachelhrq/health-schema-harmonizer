"""Best-first (Dijkstra) crosswalk search over the bipartite alignment graph.

A crosswalk is a path that alternates partitions:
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
from .models import SURVEYS, AlignmentEdge, SurveyVariable, UnknownNodeError


@dataclass(frozen=True)
class CrosswalkPath:
    """One resolved route from a source variable to a target variable.

    Invariants:
        * ``node_uids`` alternates variable, construct, variable, ... and has ``hops + 1``
          entries, so ``hops`` is always even and at least 2.
        * ``confidence`` equals the product of ``edges`` confidences.
    """

    source: SurveyVariable
    target: SurveyVariable
    node_uids: tuple[str, ...]
    edges: tuple[AlignmentEdge, ...]
    confidence: float

    @property
    def hops(self) -> int:
        return len(self.edges)

    @property
    def is_direct(self) -> bool:
        """True when one shared construct links both surveys (a 2-hop path)."""
        return self.hops == 2

    @property
    def is_proxy(self) -> bool:
        """True when any edge on the route is a proxy rather than an exact alignment."""
        return any(e.kind == "proxy" for e in self.edges) or self.hops > 2

    @property
    def is_composite(self) -> bool:
        return any(e.is_composite for e in self.edges)

    @property
    def constructs(self) -> tuple[str, ...]:
        return self.node_uids[1::2]

    @property
    def unit_mismatch(self) -> bool:
        """True when source and target are not measured on the same unit of analysis."""
        return self.source.unit_of_analysis != self.target.unit_of_analysis

    def describe(self) -> str:
        return " -> ".join(self.node_uids) + f"  (w={self.confidence:.3f})"


def _neighbours(graph: SchemaAlignmentGraph, uid: str):
    """Yield ``(next_uid, edge)`` for every edge incident to ``uid``, in either direction."""
    if graph.is_variable(uid):
        for e in graph.edges_from_variable(uid):
            yield e.construct.construct_id, e
    else:
        for e in graph.edges_from_construct(uid):
            for v in e.source_vars:
                yield v.uid, e


def find_crosswalk(graph: SchemaAlignmentGraph, source_uid: str, target_survey: str,
                   min_confidence: float = 0.0, max_hops: int = 4) -> list[CrosswalkPath]:
    """Return every reachable variable in ``target_survey``, best path first.

    Args:
        source_uid: a registered variable uid such as ``"PSID:ER84931"``.
        target_survey: one of :data:`~harmonizer.models.SURVEYS`.
        min_confidence: edges weaker than this are not traversed, so raising the threshold
            prunes proxy bridges before it prunes exact alignments.
        max_hops: maximum edges in a path; 2 is a direct crosswalk, 4 allows one bridge.

    Returns:
        Paths sorted by descending confidence, then by target uid for stability. Empty when
        the target survey is unreachable; :func:`diagnose` explains why.

    Raises:
        UnknownNodeError: ``source_uid`` is not a variable in the graph.
        ValueError: ``target_survey`` is not a known survey.
    """
    if target_survey not in SURVEYS:
        raise ValueError(f"unknown survey {target_survey!r}; expected one of {SURVEYS}")
    if not graph.is_variable(source_uid):
        raise UnknownNodeError(source_uid, "expected a registered survey variable")

    # cost = -ln(confidence) >= 0; state is (uid, hops) so hop-limited routes stay optimal.
    start = (source_uid, 0)
    dist: dict[tuple[str, int], float] = {start: 0.0}
    prev: dict[tuple[str, int], tuple[tuple[str, int], AlignmentEdge]] = {}
    queue: list[tuple[float, str, int]] = [(0.0, source_uid, 0)]
    finalised: set[tuple[str, int]] = set()

    while queue:
        cost, uid, hops = heapq.heappop(queue)
        state = (uid, hops)
        if state in finalised:
            continue
        finalised.add(state)
        if hops >= max_hops:
            continue
        for nxt, edge in _neighbours(graph, uid):
            if edge.confidence < min_confidence:
                continue
            nxt_state = (nxt, hops + 1)
            nxt_cost = cost - math.log(edge.confidence)
            if nxt_cost < dist.get(nxt_state, math.inf) - 1e-12:
                dist[nxt_state] = nxt_cost
                prev[nxt_state] = (state, edge)
                heapq.heappush(queue, (nxt_cost, nxt, hops + 1))

    best: dict[str, tuple[float, tuple[str, int]]] = {}
    for (uid, hops), cost in dist.items():
        if hops == 0 or hops % 2 or uid == source_uid:
            continue
        if not graph.is_variable(uid) or graph[uid].survey != target_survey:
            continue
        if uid not in best or cost < best[uid][0] - 1e-12:
            best[uid] = (cost, (uid, hops))

    paths = [_rebuild(graph, source_uid, state, prev) for _, state in best.values()]
    paths.sort(key=lambda p: (-p.confidence, p.target.uid))
    return paths


def _rebuild(graph: SchemaAlignmentGraph, source_uid: str, state: tuple[str, int],
             prev: dict) -> CrosswalkPath:
    uids: list[str] = [state[0]]
    edges: list[AlignmentEdge] = []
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
             min_confidence: float = 0.0, max_hops: int = 4) -> str:
    """Explain in one sentence why a crosswalk search returned nothing (or what it found)."""
    paths = find_crosswalk(graph, source_uid, target_survey, min_confidence, max_hops)
    if paths:
        return (f"{len(paths)} path(s); best {paths[0].describe()}")
    reachable = [c.construct_id for c in graph.constructs_for(source_uid)]
    if not reachable:
        return f"no path: {source_uid} measures no construct in this graph."
    covered = [c for c in reachable if graph.variables_for(c, survey=target_survey)]
    if covered:
        return (f"no path: constructs {covered} reach {target_survey} but every route is "
                f"below the confidence threshold {min_confidence}.")
    return (f"no path: {source_uid} measures {reachable}, and no variable in {target_survey} "
            f"measures any of those constructs within {max_hops} hops. "
            f"{target_survey} appears to have a genuine blind spot here.")
