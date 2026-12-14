"""Measure how often a cross-survey answer needs graph search.

For every source variable and every other survey, the graph search returns a set of target
variables. A plain ``construct -> survey -> variables`` dictionary
(:class:`~harmonizer.baseline.FlatConstructIndex`) returns the subset that shares a construct
with the source. The difference is the work only the graph does: bridges through a third
survey, conversions between constructs, and routes across waves.
"""
from __future__ import annotations

from dataclasses import dataclass

from .baseline import FlatConstructIndex
from .crosswalk import find_crosswalk
from .graph import SchemaAlignmentGraph


@dataclass(frozen=True)
class ShareResult:
    """Counts over (source variable, target variable) pairs reachable in another survey.

    Invariant: ``0 <= graph_only <= total``.
    """

    total: int
    graph_only: int

    @property
    def share(self) -> float:
        return self.graph_only / self.total if self.total else 0.0


def _later_waves(graph: SchemaAlignmentGraph, uid: str) -> set[str]:
    """``uid`` plus every variable reachable by following lineage forward in time."""
    seen, stack = {uid}, [uid]
    while stack:
        for edge in graph.lineage_from(stack.pop()):
            if edge.target.uid not in seen:
                seen.add(edge.target.uid)
                stack.append(edge.target.uid)
    return seen


def graph_only_share(graph: SchemaAlignmentGraph, max_hops: int = 4,
                     max_lineage: int = 4, lineage_aware: bool = False) -> ShareResult:
    """Count reachable pairs, and how many of them the flat dictionary cannot return.

    With ``lineage_aware`` the rival is a stronger flat index that also keeps a successor
    dictionary per variable, so a route that only follows lineage and then shares a
    construct is not counted as graph-only. What remains needs a bridge, a derivation, or a
    combination of those with lineage.
    """
    flat = FlatConstructIndex.from_graph(graph)
    total = graph_only = 0
    for uid, variable in graph.variables.items():
        for survey in graph.surveys():
            if survey == variable.survey:
                continue
            sources = _later_waves(graph, uid) if lineage_aware else {uid}
            direct = {t for src in sources for t in flat.lookup(src, survey)}
            for path in find_crosswalk(graph, uid, survey, 0.0, max_hops,
                                       max_lineage=max_lineage):
                total += 1
                graph_only += path.target.uid not in direct
    return ShareResult(total, graph_only)
