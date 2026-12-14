"""Pooling planner: overlap of year coverage, break checks, and an evidence-backed verdict."""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Iterable

from .catalog import Catalog
from .models import Break, Coverage, Variable, worst


@dataclass
class PoolingPlan:
    """Result of planning a pooled analysis.

    Invariants: verdict == worst(break verdicts, equivalence verdicts, overlap verdict);
    every non-`safe` verdict has at least one reason; every break in `breaks` has a
    citation listed in `citations`.
    """

    variables: list[Variable]
    coverages: dict[str, Coverage]
    overlap: Coverage
    segments: dict[str, list[Coverage]]
    breaks: list[Break]
    verdict: str
    reasons: list[str] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    lineages: dict[str, list[Variable]] = field(default_factory=dict)
    recodes: list = field(default_factory=list)


def _applicable(catalog: Catalog, var: Variable, years: Coverage) -> list[Break]:
    return [b for b in catalog.breaks
            if b.dataset == var.dataset
            and (not b.applies_to or var.name in b.applies_to)
            and b.affects(years)]


def assess_range(catalog: Catalog, var_id: str, years: Coverage) -> tuple[str, list[Break]]:
    """Verdict for using one variable across `years`: worst severity of breaks the range crosses."""
    var = catalog.variables[var_id]
    brks = _applicable(catalog, var, years)
    return (worst("safe", *(b.severity for b in brks)), brks)


def _series_key(catalog: Catalog, var_id: str) -> str:
    v = catalog.variables[var_id]
    return f"{v.dataset}:{v.series_id}" if v.series_id else v.var_id


def plan(catalog: Catalog, var_ids: list[str], recodes: Iterable = ()) -> PoolingPlan:
    """Plan pooling of `var_ids` (PSID ids stand for their whole wave series)."""
    variables = [catalog.variables[v] for v in var_ids]
    coverages = {v: catalog.coverage_of(v) for v in var_ids}
    overlap = None
    for c in coverages.values():
        overlap = c if overlap is None else overlap & c
    overlap = overlap or Coverage()

    verdicts: list[str] = []
    reasons: list[str] = []
    all_breaks: list[Break] = []
    segments: dict[str, list[Coverage]] = {}

    no_overlap = len(var_ids) > 1 and not overlap
    if no_overlap:
        verdicts.append("unverified")
        reasons.append("no overlapping years")

    scope = overlap if len(var_ids) > 1 else None  # pooled use is confined to the overlap
    for vid, var in zip(var_ids, variables):
        if no_overlap:  # nothing can be pooled, so there is no range to check for breaks
            segments[vid] = []
            continue
        rng = scope if scope is not None else coverages[vid]
        verdict, brks = assess_range(catalog, vid, rng)
        verdicts.append(verdict)
        for b in brks:
            if b not in all_breaks:
                all_breaks.append(b)
            reasons.append(f"{vid}: {b.kind} break at {b.year} ({b.severity}) - {b.description} "
                           f"[{b.citation}]")
        segments[vid] = rng.split_at(b.year for b in brks)

    linked = {frozenset((_series_key(catalog, r.source_var), _series_key(catalog, r.target_var)))
              for r in recodes}
    for a, b in combinations(var_ids, 2):
        ka, kb = _series_key(catalog, a), _series_key(catalog, b)
        if ka != kb and frozenset((ka, kb)) not in linked:
            verdicts.append("unverified")
            reasons.append(f"{a} and {b}: no curated equivalence")

    verdict = worst("safe", *verdicts)
    citations = list(dict.fromkeys(b.citation for b in all_breaks))
    used = [r for r in recodes if {r.source_var, r.target_var} <= set(var_ids)]
    lineages = {v: catalog.lineage(v) for v in var_ids}
    return PoolingPlan(variables, coverages, overlap, segments, all_breaks, verdict,
                       reasons, citations, lineages, used)
