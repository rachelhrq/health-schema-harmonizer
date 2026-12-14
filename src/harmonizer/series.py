"""A topic across time: follow one survey's variable back through its earlier waves.

Lineage edges point forward in time, so a series starts from each base-wave variable that
measures the construct and walks them backward. Where a variable has more than one
predecessor (a question was split), each distinct chain is its own series.
"""
from __future__ import annotations

from dataclasses import dataclass

from .graph import SchemaAlignmentGraph
from .models import LineageEdge, SurveyVariable


@dataclass(frozen=True)
class SeriesPoint:
    """One wave of a series. ``link`` is the lineage edge into this point (``None`` first)."""

    variable: SurveyVariable
    link: LineageEdge | None


@dataclass(frozen=True)
class Series:
    """One chain of a survey's variable across waves, oldest first.

    Invariants:
        * points are ordered by strictly increasing wave;
        * ``confidence`` is the product of the link confidences (1.0 for a single point);
        * ``breaks`` are exactly the links whose ``is_break`` is true.
    """

    survey: str
    construct_id: str
    points: tuple[SeriesPoint, ...]
    confidence: float
    breaks: tuple[LineageEdge, ...]


def series_for(graph: SchemaAlignmentGraph, construct_id: str, survey: str) -> list[Series]:
    """Every lineage chain ending in a base-wave variable of ``survey`` for ``construct_id``."""
    out: list[Series] = []

    def walk(var: SurveyVariable, later: list[SeriesPoint]) -> None:
        # ``later`` holds the points after ``var``; each carries the link out of its predecessor.
        preds = graph.lineage_to(var.uid)
        if not preds:
            first = SeriesPoint(var, None)
            points = (first, *later)
            links = tuple(p.link for p in points if p.link is not None)
            conf = 1.0
            for link in links:
                conf *= link.confidence
            out.append(Series(survey, construct_id, points, conf,
                              tuple(link for link in links if link.is_break)))
            return
        for edge in preds:
            walk(edge.source, [SeriesPoint(var, edge), *later])

    for var in graph.variables_for(construct_id, survey=survey):
        walk(var, [])
    return out
