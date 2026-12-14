"""A small typed graph (Runestone Vertex/Graph pattern), built from scratch.

Edge kinds: MEASURES (Variable -> Concept) and NEXT_WAVE (Variable -> Variable).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator

from .models import Variable

MEASURES = "MEASURES"
NEXT_WAVE = "NEXT_WAVE"


@dataclass
class Vertex:
    """A graph node: unique key, kind ('variable' | 'concept'), and a payload object."""

    key: str
    kind: str
    payload: Any


class Graph:
    """Typed directed graph with forward and reverse adjacency.

    Invariants: vertex keys are unique; MEASURES edges go Variable->Concept only;
    NEXT_WAVE edges join variables of the same dataset and series with strictly
    increasing years (src max year < dst min year), so no cycle can exist.
    """

    def __init__(self) -> None:
        self._v: dict[str, Vertex] = {}
        self._out: dict[str, list[tuple[str, str, float]]] = {}
        self._in: dict[str, list[tuple[str, str, float]]] = {}

    def add_vertex(self, key: str, kind: str, payload: Any) -> Vertex:
        if key in self._v:
            raise ValueError(f"duplicate vertex {key!r}")
        v = Vertex(key, kind, payload)
        self._v[key] = v
        self._out[key], self._in[key] = [], []
        return v

    def add_edge(self, src: str, dst: str, kind: str, weight: float = 1.0) -> None:
        if src not in self._v or dst not in self._v:
            raise KeyError("both endpoints must exist")
        s, d = self._v[src], self._v[dst]
        if kind == MEASURES:
            if s.kind != "variable" or d.kind != "concept":
                raise ValueError("MEASURES must go Variable -> Concept")
        elif kind == NEXT_WAVE:
            if s.kind != "variable" or d.kind != "variable":
                raise ValueError("NEXT_WAVE must join two variables")
            a, b = s.payload, d.payload
            if a.dataset != b.dataset:
                raise ValueError("NEXT_WAVE cannot cross datasets")
            if a.series_id is None or a.series_id != b.series_id:
                raise ValueError("NEXT_WAVE requires the same series")
            if not (a.coverage and b.coverage and max(a.coverage) < min(b.coverage)):
                raise ValueError("NEXT_WAVE years must strictly increase")
        else:
            raise ValueError(f"unknown edge kind {kind!r}")
        self._out[src].append((dst, kind, weight))
        self._in[dst].append((src, kind, weight))

    def neighbors(self, key: str, kind: str | None = None) -> list[tuple[Vertex, dict]]:
        return [(self._v[k], {"kind": ek, "weight": w})
                for k, ek, w in self._out[key] if kind is None or ek == kind]

    def predecessors(self, key: str, kind: str | None = None) -> list[tuple[Vertex, dict]]:
        return [(self._v[k], {"kind": ek, "weight": w})
                for k, ek, w in self._in[key] if kind is None or ek == kind]

    def lineage(self, var_key: str) -> list[Variable]:
        """Full NEXT_WAVE chain through var_key, ascending by year. O(W)."""
        root = var_key
        while True:
            prev = self.predecessors(root, NEXT_WAVE)
            if not prev:
                break
            root = prev[0][0].key
        chain, cur = [self._v[root].payload], root
        while True:
            nxt = self.neighbors(cur, NEXT_WAVE)
            if not nxt:
                break
            cur = nxt[0][0].key
            chain.append(self._v[cur].payload)
        return chain

    def concept_members(self, concept_key: str, min_weight: float = 0.0) -> list[Variable]:
        return [v.payload for v, e in self.predecessors(concept_key, MEASURES)
                if e["weight"] >= min_weight]

    def __len__(self) -> int:
        return len(self._v)

    def __contains__(self, key: str) -> bool:
        return key in self._v

    def __getitem__(self, key: str) -> Vertex:
        return self._v[key]

    def __iter__(self) -> Iterator[Vertex]:
        return iter(self._v.values())
