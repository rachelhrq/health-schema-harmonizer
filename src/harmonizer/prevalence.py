"""Harmonized prevalence over respondent microdata.

Each survey's rows are recoded through the alignment edge that measures the construct, then
summarised with that survey's own final weight. Nothing is pooled across surveys: the three
frames have different sampling designs and different units of analysis, so the output is
three comparable-looking numbers with the reasons they may not be comparable attached to
each one. That is the honest version of "harmonized prevalence", and the caveats are part of
the result rather than a footnote in the interface.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .graph import SchemaAlignmentGraph
from .models import AlignmentEdge

#: per-survey column conventions
WEIGHT_COLUMN = {"BRFSS": "_LLCPWT", "MEPS": "PERWT23F", "PSID": "ER35265"}
AGE_COLUMN = {"BRFSS": "_AGEG5YR", "MEPS": "AGE23X", "PSID": "ER35104"}
SEX_COLUMN = {"BRFSS": "SEXVAR", "MEPS": "SEX", "PSID": "ER32000"}

#: Rows that count as analytic records for a survey, as ``(column, allowed values)``.
#: PSID merges family-file health items onto every member of the family, so the reference
#: person's diabetes answer appears on the spouse's and the children's rows too. Counting
#: all of them would weight each family by its size and report one person's health several
#: times, so PSID is restricted to reference persons (ER35103 == 10). BRFSS and MEPS are
#: already one row per respondent and need no restriction.
ANALYTIC_FRAME: dict[str, tuple[str, frozenset[int]]] = {
    "PSID": ("ER35103", frozenset({10})),
}

#: lower bound in years of each BRFSS five-year age band (code 14 is missing)
BRFSS_BAND_FLOOR = {1: 18, 2: 25, 3: 30, 4: 35, 5: 40, 6: 45, 7: 50, 8: 55,
                    9: 60, 10: 65, 11: 70, 12: 75, 13: 80}

FRAME_CAVEAT = {
    "BRFSS": "BRFSS covers non-institutionalised adults 18 and over only.",
    "MEPS": "MEPS covers all ages; several condition items are asked of adults 18 and over.",
    "PSID": "PSID estimates describe family reference persons only (ER35103 = 10); the "
            "family-file health items are merged onto every family member, so other rows "
            "would repeat one person's answer.",
}


@dataclass(frozen=True)
class PrevalenceResult:
    """One survey's estimate for one construct, with everything needed to read it honestly."""

    construct_id: str
    survey: str
    variable_uids: tuple[str, ...]
    statistic: str
    weighted_estimate: float | None
    unweighted_estimate: float | None
    n: int
    n_missing: int
    confidence: float
    is_proxy: bool
    unit_of_analysis: str
    caveats: tuple[str, ...]


def harmonize_column(df: pd.DataFrame, edge: AlignmentEdge) -> pd.Series:
    """Apply ``edge``'s recode row by row, returning a column in the canonical domain."""
    codes = [v.code for v in edge.source_vars]
    present = [c for c in codes if c in df.columns]
    if not present:
        return pd.Series([None] * len(df), index=df.index, dtype="object")
    records = df[present].to_dict("records")
    return pd.Series([edge.recode_fn(r) for r in records], index=df.index, dtype="object")


def _row_filter(df: pd.DataFrame, survey: str, min_age: int | None,
                max_age: int | None, sex: int | None,
                age_sentinels: frozenset = frozenset()) -> pd.Series:
    keep = pd.Series(True, index=df.index)
    frame = ANALYTIC_FRAME.get(survey)
    if frame and frame[0] in df.columns:
        keep &= df[frame[0]].isin(frame[1]).fillna(False)
    age_col = AGE_COLUMN.get(survey)
    if age_col in df.columns and (min_age is not None or max_age is not None):
        if survey == "BRFSS":
            floor = df[age_col].map(BRFSS_BAND_FLOOR)
            if min_age is not None:
                keep &= floor.ge(min_age).fillna(False)
            if max_age is not None:
                keep &= floor.le(max_age).fillna(False)
        else:
            age = pd.to_numeric(df[age_col], errors="coerce")
            if age_sentinels:
                age = age.mask(age.isin(set(age_sentinels)))
            keep &= age.ge(0).fillna(False)
            if min_age is not None:
                keep &= age.ge(min_age).fillna(False)
            if max_age is not None:
                keep &= age.le(max_age).fillna(False)
    sex_col = SEX_COLUMN.get(survey)
    if sex is not None and sex_col in df.columns:
        keep &= df[sex_col].eq(sex).fillna(False)
    return keep


def prevalence(graph: SchemaAlignmentGraph, frames: dict[str, pd.DataFrame],
               construct_id: str, min_age: int | None = None,
               max_age: int | None = None, sex: int | None = None) -> list[PrevalenceResult]:
    """Estimate ``construct_id`` in every supplied survey, best edge per survey.

    Binary constructs return a weighted proportion; ordinal and continuous constructs return
    a weighted mean. Surveys whose frame lacks the needed columns are skipped silently, which
    is what makes a blind spot show up as an absent row rather than a zero.
    """
    construct = graph.constructs.get(construct_id)
    if construct is None:
        return []
    results: list[PrevalenceResult] = []
    for survey in sorted(frames):
        df = frames[survey]
        edges = [e for e in graph.edges_from_construct(construct_id) if e.survey == survey]
        if not edges:
            continue
        # Best edge whose source columns are actually present: an extract that omits the
        # preferred variable should fall back to a weaker one, not vanish from the output.
        edge = next((e for e in sorted(edges, key=lambda e: -e.confidence)
                     if all(v.code in df.columns for v in e.source_vars)), None)
        if edge is None:
            continue
        age_var = graph.variables.get(f"{survey}:{AGE_COLUMN.get(survey)}")
        keep = _row_filter(df, survey, min_age, max_age, sex,
                           age_var.sentinels if age_var else frozenset())
        sub = df[keep]
        values = harmonize_column(sub, edge)
        valid = values.notna()
        n_missing = int((~valid).sum())
        series = values[valid]
        statistic = "proportion" if construct.data_type == "binary" else "mean"
        numeric = series.map(lambda v: float(v) if not isinstance(v, bool) else float(v))

        weight_col = WEIGHT_COLUMN.get(survey)
        if weight_col in sub.columns:
            w = pd.to_numeric(sub.loc[valid, weight_col], errors="coerce").fillna(0.0)
            total = float(w.sum())
            weighted = float((numeric * w).sum() / total) if total > 0 else None
        else:
            weighted = None
        unweighted = float(numeric.mean()) if len(numeric) else None

        caveats = [FRAME_CAVEAT.get(survey, "")]
        if edge.kind == "proxy":
            caveats.append(
                f"Proxy alignment at confidence {edge.confidence:.2f}, not an exact match.")
        if edge.is_composite:
            caveats.append(f"Composite of {len(edge.source_vars)} items combined with logical OR.")
        unit = edge.source_vars[0].unit_of_analysis
        if unit != "person":
            caveats.append(
                f"UNIT MISMATCH: measured at the {unit} level, so it does not establish "
                "the status of an individual respondent.")
        if edge.notes:
            caveats.append(edge.notes)

        results.append(PrevalenceResult(
            construct_id, survey, tuple(v.uid for v in edge.source_vars), statistic,
            weighted, unweighted, int(valid.sum()), n_missing, edge.confidence,
            edge.kind == "proxy", unit, tuple(c for c in caveats if c)))
    return results


def prevalence_frame(results: list[PrevalenceResult]) -> pd.DataFrame:
    """Estimates as a table, one row per survey."""
    return pd.DataFrame([{
        "survey": r.survey, "variables": ", ".join(r.variable_uids),
        "statistic": r.statistic, "weighted": r.weighted_estimate,
        "unweighted": r.unweighted_estimate, "n": r.n, "missing": r.n_missing,
        "confidence": r.confidence, "proxy": r.is_proxy, "unit": r.unit_of_analysis,
    } for r in results])
