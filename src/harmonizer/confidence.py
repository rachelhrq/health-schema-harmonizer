"""What an edge confidence means, as named bands the interface can draw and explain."""
from __future__ import annotations

from dataclasses import dataclass

from .graph import SchemaAlignmentGraph


@dataclass(frozen=True)
class Band:
    """A named range ``[low, high)`` of edge confidence; the top band includes 1.0."""

    name: str
    low: float
    high: float
    color: str
    meaning: str


BANDS = (
    Band("Weak stand-in", 0.0, 0.70, "#b23b3b",
         "Related but clearly different, such as family-level coverage for one person."),
    Band("Caution", 0.70, 0.80, "#c77c11",
         "A proxy or a break between years. Read the note before comparing."),
    Band("Close match", 0.80, 0.95, "#2e6da4",
         "Same idea with some difference in wording, period or coding."),
    Band("Same measure", 0.95, 1.0, "#2e7d32",
         "Same question, or items that combine into the same measure."),
)


def band_for(confidence: float) -> Band:
    return next(b for b in reversed(BANDS) if confidence >= b.low)


def all_edges(graph: SchemaAlignmentGraph) -> list:
    """Every alignment, lineage and derivation edge, each once."""
    found: dict[int, object] = {}
    for cid in graph.constructs:
        for e in (*graph.edges_from_construct(cid), *graph.derivations_from(cid)):
            found[id(e)] = e
    for uid in graph.variables:
        for e in graph.lineage_from(uid):
            found[id(e)] = e
    return list(found.values())


def links_kept(graph: SchemaAlignmentGraph, threshold: float) -> tuple[int, int]:
    """``(edges at or above threshold, all edges)``."""
    edges = all_edges(graph)
    return sum(e.confidence >= threshold for e in edges), len(edges)
