"""MEPS HC-251 (2023 Full Year Consolidated): a 1,374-column xlsx.

Only the fifteen analysis columns are kept. The workbook is read once in read-only mode and
the needed column indices are picked from the header row, so the 73 MB file never becomes a
1,374-column frame in memory.
"""
from __future__ import annotations

from pathlib import Path

import openpyxl
import pandas as pd

from ..models import SchemaValidationError

MEPS_FIELDS: tuple[str, ...] = (
    "DUPERSID", "RTHLTH53", "DIABDX_M18", "HIBPDX", "ASTHDX", "MIDX", "CHDDX", "ANGIDX",
    "STRKDX", "INSCOV23", "AFRDCA42", "TOTSLF23", "AGE23X", "SEX", "PERWT23F",
)


def extract_meps(xlsx_path: Path) -> pd.DataFrame:
    """Return the declared MEPS columns.

    Raises:
        SchemaValidationError: a declared column is absent from the header row, which is the
            contract's "fail at load time rather than silently during queries" rule.
    """
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    header = [str(h) if h is not None else "" for h in next(rows)]
    missing = [c for c in MEPS_FIELDS if c not in header]
    if missing:
        raise SchemaValidationError(
            f"MEPS extract {Path(xlsx_path).name} is missing required columns: {missing}")
    idx = [header.index(c) for c in MEPS_FIELDS]
    data = [[row[i] if i < len(row) else None for i in idx] for row in rows]
    wb.close()
    df = pd.DataFrame(data, columns=list(MEPS_FIELDS))
    for col in df.columns:
        if col != "DUPERSID":
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


