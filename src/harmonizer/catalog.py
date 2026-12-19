"""Group, search and sort the source variables for the interface.

A variable's area is its construct's ``domain``. Earlier-wave variables have no alignment
edge of their own, so they take the topic of the successor their lineage leads to.
"""
from __future__ import annotations

from dataclasses import dataclass

from .graph import SchemaAlignmentGraph
from .models import BASE_WAVE

UNMAPPED = "Not mapped to a topic"
AREAS = {
    "general_health": "General health",
    "chronic_condition": "Chronic conditions",
    "access": "Access to care",
    "utilization": "Spending and use",
    "demographic": "Demographics",
}
AREA_ORDER = (*AREAS.values(), UNMAPPED)
SORTS = ("Area and topic", "Survey", "Variable name", "Newest wave")


@dataclass(frozen=True)
class CatalogEntry:
    """One variable with the area and topic it is filed under.

    Invariants:
        * ``area`` is one of :data:`AREA_ORDER`.
        * ``topic`` is empty exactly when ``area`` is :data:`UNMAPPED`.
    """

    uid: str
    survey: str
    wave: int
    label: str
    question: str
    area: str
    topic: str


def area_of(graph: SchemaAlignmentGraph, uid: str) -> tuple[str, str]:
    """Return ``(area, topic)`` for a variable, following lineage forward if needed."""
    seen, frontier = {uid}, [uid]
    while frontier:
        current = frontier.pop(0)
        constructs = graph.constructs_for(current)
        if constructs:
            # A variable measuring two constructs is filed under the more specific one.
            construct = constructs[-1]
            return AREAS.get(construct.domain, construct.domain), construct.construct_id
        for edge in graph.lineage_from(current):
            if edge.target.uid not in seen:
                seen.add(edge.target.uid)
                frontier.append(edge.target.uid)
    return UNMAPPED, ""


def catalog_entries(graph: SchemaAlignmentGraph,
                    earlier: bool = False) -> list[CatalogEntry]:
    """Every current-wave variable, or every wave when ``earlier`` is true."""
    return [CatalogEntry(uid, v.survey, v.wave, v.label, v.question_text or "",
                         *area_of(graph, uid))
            for uid, v in graph.variables.items() if earlier or v.wave == BASE_WAVE]


def _sort_key(sort: str):
    def by_topic(e):
        return AREA_ORDER.index(e.area), e.topic, e.survey, e.uid

    return {"Area and topic": by_topic,
            "Survey": lambda e: (e.survey, *by_topic(e)),
            "Variable name": lambda e: (e.uid.split(":")[1], e.survey),
            "Newest wave": lambda e: (-e.wave, *by_topic(e))}[sort]


def search(entries: list[CatalogEntry], query: str = "", areas=(), surveys=(),
           sort: str = SORTS[0]) -> list[CatalogEntry]:
    """Filter by every word of ``query``, then by area and survey, then sort.

    An empty ``areas`` or ``surveys`` means no restriction.
    """
    words = query.lower().split()

    def matches(e: CatalogEntry) -> bool:
        text = " ".join((e.uid, e.label, e.question, e.area, e.topic)).lower()
        return (all(w in text for w in words)
                and (not areas or e.area in areas)
                and (not surveys or e.survey in surveys))

    return sorted(filter(matches, entries), key=_sort_key(sort))
