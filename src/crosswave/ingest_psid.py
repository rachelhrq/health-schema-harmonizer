"""Parse PSID's Cross-Year Index (psid.xlsx) and individual-file label statements.

Cross-year index layout (checked 2026-12-08 against the PSID Data Center download):
columns TYPE, CATEGORY, TEXT, HEAD_WIFE, VAR_COUNT, then one column per wave
Y1968 ... Y2023 (biennial after 1997). Each row is one question series; a cell
holds that wave's variable name (e.g. ER30003) or is blank if not asked.
TEXT is a hierarchy "01>TOPIC\\n02>Subtopic\\n03>item:".
TYPE is INDIVIDUAL, FAMILY PUBLIC, or FAMILY RESTRICTED; restricted rows are
excluded because their data are not publicly distributed.

Per-wave labels come from the individual file's Stata setup (IND2023ER.do):
    label variable  ER30003      "RELATIONSHIP TO HEAD                  68" ;
Family-file variables have no label file here, so they fall back to TEXT.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

PUBLIC_TYPES = {"INDIVIDUAL", "FAMILY PUBLIC"}
_LABEL_RE = re.compile(r'label\s+variable\s+(\S+)\s+"([^"]*)"')


def parse_label_file(do_path: Path) -> dict[str, str]:
    """Return {ER name: label} with internal runs of spaces collapsed."""
    text = Path(do_path).read_text(errors="replace")
    return {m.group(1): " ".join(m.group(2).split()) for m in _LABEL_RE.finditer(text)}


def clean_text(text: str) -> str:
    """Flatten '01>A\\n02>B:' into 'A / B'."""
    parts = [seg.split(">", 1)[-1].strip().rstrip(":").strip()
             for seg in str(text).splitlines() if seg.strip()]
    return " / ".join(p for p in parts if p)


def parse_crosswalk(xlsx_path: Path, labels: dict[str, str]) -> list[dict]:
    """Return public series: {"series_id", "type", "label", "waves": [{"year","name","label"}]}.

    Waves are sorted by year and skip blank cells; series_id is the first wave's name.
    """
    df = pd.read_excel(xlsx_path)
    year_cols = sorted((c for c in df.columns if re.fullmatch(r"Y\d{4}", str(c))),
                       key=lambda c: int(c[1:]))
    series = []
    for _, row in df.iterrows():
        if str(row["TYPE"]).strip() not in PUBLIC_TYPES:
            continue
        text = clean_text(row["TEXT"])
        waves = []
        for col in year_cols:
            cell = row[col]
            if pd.isna(cell) or not str(cell).strip():
                continue
            name = str(cell).strip()
            waves.append({"year": int(col[1:]), "name": name,
                          "label": labels.get(name, text)})
        if waves:
            series.append({"series_id": waves[0]["name"], "type": str(row["TYPE"]).strip(),
                           "label": text, "waves": waves})
    return series
