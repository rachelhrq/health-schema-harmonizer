"""Islands of comparability: connected components of the alignment graph.

Two variables are on the same island when some chain of alignment edges (and derivations)
at or above a confidence threshold connects them. Raising the threshold splits islands, which
shows where comparability rests on weak links. Union-find with path compression and union by
size gives near-linear time in the number of edges.
"""
from __future__ import annotations

from .graph import SchemaAlignmentGraph


class UnionFind:
    """Disjoint sets over hashable items.

    Invariants: ``find`` returns the same root for every member of a set; unseen items are
    their own root; ``union`` merges the smaller set into the larger.
    """

    def __init__(self) -> None:
        self._parent: dict = {}
        self._size: dict = {}

    def find(self, item):
        if item not in self._parent:
            return item
        root = item
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[item] != root:  # path compression
            self._parent[item], item = root, self._parent[item]
        return root

    def union(self, a, b) -> None:
        for x in (a, b):
            if x not in self._parent:
                self._parent[x], self._size[x] = x, 1
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self._size[ra] < self._size[rb]:
            ra, rb = rb, ra
        self._parent[rb] = ra
        self._size[ra] += self._size[rb]


def survey_islands(graph: SchemaAlignmentGraph,
                   min_confidence: float = 0.0) -> list[frozenset[str]]:
    """Groups of variable uids connected through constructs at ``min_confidence`` or above.

    Returns islands largest first, ties broken by smallest uid. A variable with no qualifying
    edge is its own island, which is how a blind spot shows up.
    """
    uf = UnionFind()
    for uid, edges in graph.var_to_constructs.items():
        for e in edges:
            if e.confidence >= min_confidence:
                uf.union(uid, e.construct.construct_id)
    for construct_id in graph.constructs:
        for d in graph.derivations_from(construct_id):
            if d.confidence >= min_confidence:
                uf.union(d.source.construct_id, d.target.construct_id)
    groups: dict[str, set[str]] = {}
    for uid in graph.variables:
        groups.setdefault(uf.find(uid), set()).add(uid)
    islands = [frozenset(g) for g in groups.values()]
    return sorted(islands, key=lambda i: (-len(i), min(i)))
