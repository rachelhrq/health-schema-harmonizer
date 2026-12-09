"""Extract variable-level metadata from a GSS cumulative Stata file.

Reads the file in row chunks so the full (rows x ~6,000 columns) matrix is never
held in memory. For each variable we record its label, its value labels, and the
set of survey years in which at least one respondent has a non-missing value.
Stata extended missing codes (.d, .i, .n, ...) are read as NaN by pandas, so
"asked in year Y" means "some respondent in year Y has a real response".
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

YEAR_COLUMN_CANDIDATES = ("year", "YEAR")

# Value labels that mark a code as "no substantive answer". ICPSR's GSS cumulative
# file stores these as ordinary numbers (e.g. 0=IAP, 98=DK, 99=NA), not as Stata
# missing values, so they must be removed before deciding which years asked a question.
MISSING_LABELS = {"IAP", "DK", "NA", "DONT KNOW", "DON'T KNOW", "NO ANSWER",
                  "NOT APPLICABLE", "INAPPLICABLE", "REFUSED", "SKIPPED ON WEB",
                  "UNCODEABLE", "NOT AVAILABLE IN THIS YEAR", "NOT ASKED"}


def _is_missing_label(label: str) -> bool:
    norm = re.sub(r"[^A-Z' ]", " ", str(label).upper())
    norm = " ".join(norm.split())
    return norm in MISSING_LABELS


def _value_label_map(reader) -> dict[str, dict[str, str]]:
    """Map variable name -> {code: label} using the reader's label-set table."""
    sets = reader.value_labels()
    varlist = getattr(reader, "_varlist", [])
    lbllist = getattr(reader, "_lbllist", [])
    out: dict[str, dict[str, str]] = {}
    for var, lbl in zip(varlist, lbllist):
        if lbl and lbl in sets:
            out[var] = {str(int(k)) if float(k).is_integer() else str(k): str(v)
                        for k, v in sets[lbl].items()}
    return out


def extract_gss_metadata(dta_path: Path, chunksize: int = 5000) -> list[dict]:
    """Return one dict per variable asked in at least one year.

    Each dict: {"name": lowercase str, "label": str, "years": sorted list[int],
    "value_labels": dict[str, str]}. Variables never asked are omitted.
    """
    with pd.read_stata(dta_path, iterator=True, convert_categoricals=False) as r0:
        labels = r0.variable_labels()
        value_labels = _value_label_map(r0)
    missing_codes = {var: {float(k) for k, v in vl.items() if _is_missing_label(v)}
                     for var, vl in value_labels.items()}
    missing_codes = {k: v for k, v in missing_codes.items() if v}
    asked: pd.DataFrame | None = None
    with pd.read_stata(dta_path, iterator=True, chunksize=chunksize,
                       convert_categoricals=False) as reader:
        for chunk in reader:
            year_col = next(c for c in chunk.columns
                            if c in YEAR_COLUMN_CANDIDATES)
            real = chunk.notna()
            for var, codes in missing_codes.items():
                if var in chunk.columns and var != year_col:
                    real[var] &= ~chunk[var].isin(codes)
            part = real.groupby(chunk[year_col].astype(int)).any()
            asked = part if asked is None else asked.combine(
                part, lambda a, b: a | b, fill_value=False)
    if asked is None:
        return []
    rows = []
    for name in asked.columns:
        years = sorted(int(y) for y in asked.index[asked[name].astype(bool)])
        if not years:
            continue
        rows.append({
            "name": name.lower(),
            "label": labels.get(name, ""),
            "years": years,
            "value_labels": value_labels.get(name, {}),
        })
    return rows
