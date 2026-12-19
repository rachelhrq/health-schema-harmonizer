"""NHIS 2023 Sample Adult public-use file: one CSV inside ``nhis_2023_adult_data_csv.zip``.

Only the twelve analysis columns are kept; the file has 647 columns and about 29,500 rows.
Every declared column is checked against the header, so a renamed or missing variable fails at
load time instead of silently during a query.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import pandas as pd

from ..models import SchemaValidationError

NHIS_FIELDS: tuple[str, ...] = (
    "SEX_A", "AGEP_A", "WTFA_A", "PHSTAT_A", "DIBEV_A", "HYPEV_A", "ASEV_A", "CHDEV_A",
    "MIEV_A", "STREV_A", "HICOV_A", "MEDNG12M_A",
)


def extract_nhis(zip_path: Path) -> pd.DataFrame:
    """Return the declared NHIS columns as numbers.

    Raises:
        SchemaValidationError: a declared column is absent from the CSV header.
    """
    with zipfile.ZipFile(zip_path) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        with zf.open(name) as fh:
            header = list(pd.read_csv(fh, nrows=0).columns)
        missing = [c for c in NHIS_FIELDS if c not in header]
        if missing:
            raise SchemaValidationError(
                f"NHIS extract {Path(zip_path).name} is missing required columns: {missing}")
        with zf.open(name) as fh:
            df = pd.read_csv(fh, usecols=list(NHIS_FIELDS))
    df = df[list(NHIS_FIELDS)]
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.reset_index(drop=True)
