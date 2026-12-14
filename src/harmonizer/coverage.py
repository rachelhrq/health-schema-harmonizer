"""Survey coverage and blind-spot matrix.

For each (construct, survey) pair the matrix reports how well that survey measures that
construct: an exact item, a composite of several items, a weak proxy, or nothing at all.
It is a single pass over ``construct_to_vars``, which is the structural payoff of holding the
alignment in a bipartite graph: the same question against pairwise mapping dictionaries would
mean reconciling S(S-1) tables.

The "missing" cells are the point of the matrix rather than an omission from it. A documented
gap carries the evidence for the claim, so a reader can tell "this survey does not ask it"
apart from "nobody has written the mapping yet".
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .graph import SchemaAlignmentGraph
from .models import SURVEYS

STATUS_ORDER = ("exact", "composite", "proxy", "missing")


@dataclass(frozen=True)
class CoverageCell:
    """How one survey measures one construct.

    Invariants:
        * ``status`` is one of :data:`STATUS_ORDER`.
        * ``status == "missing"`` exactly when ``variables`` is empty, and then
          ``best_confidence`` is 0.0.
    """

    construct_id: str
    survey: str
    status: str
    variables: tuple[str, ...] = ()
    best_confidence: float = 0.0
    note: str = ""

    @property
    def is_missing(self) -> bool:
        return self.status == "missing"


def coverage_matrix(graph: SchemaAlignmentGraph,
                    gaps: list[dict] | None = None) -> dict[tuple[str, str], CoverageCell]:
    """Build the full constructs x surveys matrix.

    Args:
        graph: the alignment graph.
        gaps: optional ``known_gaps`` records, used to attach evidence to missing cells.
    """
    gap_notes = {(g["survey"], g["construct"]): g["reason"] for g in (gaps or [])}
    matrix: dict[tuple[str, str], CoverageCell] = {}
    for construct_id in graph.constructs:
        for survey in SURVEYS:
            edges = [e for e in graph.edges_from_construct(construct_id) if e.survey == survey]
            if not edges:
                key = (survey, construct_id)
                note = gap_notes.get(key, f"No {survey} item is mapped to this construct.")
                matrix[(construct_id, survey)] = CoverageCell(
                    construct_id, survey, "missing", (), 0.0, note)
                continue
            best = max(edges, key=lambda e: e.confidence)
            status = "composite" if best.is_composite else (
                "proxy" if best.kind == "proxy" else "exact")
            matrix[(construct_id, survey)] = CoverageCell(
                construct_id, survey, status,
                tuple(v.uid for v in best.source_vars), best.confidence, best.notes)
    return matrix


def blind_spots(matrix: dict[tuple[str, str], CoverageCell]) -> list[CoverageCell]:
    """Cells where the survey does not measure the construct at all."""
    return [c for c in matrix.values() if c.is_missing]


def matrix_frame(matrix: dict[tuple[str, str], CoverageCell]) -> pd.DataFrame:
    """The matrix as a constructs x surveys table of status strings."""
    constructs = sorted({c for c, _ in matrix})
    return pd.DataFrame(
        [[matrix[(c, s)].status for s in SURVEYS] for c in constructs],
        index=constructs, columns=list(SURVEYS))


def confidence_frame(matrix: dict[tuple[str, str], CoverageCell]) -> pd.DataFrame:
    """The matrix as a constructs x surveys table of best confidences."""
    constructs = sorted({c for c, _ in matrix})
    return pd.DataFrame(
        [[matrix[(c, s)].best_confidence for s in SURVEYS] for c in constructs],
        index=constructs, columns=list(SURVEYS))
