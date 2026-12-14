"""PSID 2023: a Data Center custom extract (xlsx), health variables merged onto individuals.

Two wrinkles the other two surveys do not have:

1. PSID Data Center workbooks declare ``synchVertical`` on ``<sheetPr>``. openpyxl rejects
   the attribute outright (``TypeError: WorksheetProperties.__init__() got an unexpected
   keyword argument``), so :func:`sanitize_psid_xlsx` rewrites the sheet XML before reading.
   The sanitiser runs automatically and leaves the original file untouched.
2. Health items live in the *family* file and are reported for the reference person and the
   spouse separately, so each construct has two source variables, while the identifiers and
   weight come from the individual file.
"""
from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from pathlib import Path

import pandas as pd

from ..models import SchemaValidationError

#: identifiers and weight (individual file), then health items (family file)
PSID_FIELDS: tuple[str, ...] = (
    "ER30001", "ER30002", "ER32000", "ER35101", "ER35102", "ER35103", "ER35104", "ER35265",
    "ER84520", "ER84721", "ER84555", "ER84561", "ER84572", "ER84577", "ER84587",
    "ER84931", "ER84943", "ER85747",
)

_BAD_ATTRS = re.compile(
    rb'\s(synchVertical|synchHorizontal|transitionEvaluation|transitionEntry)="[^"]*"')


def sanitize_psid_xlsx(src: Path, dst: Path) -> Path:
    """Copy ``src`` to ``dst`` with sheet attributes openpyxl cannot parse removed."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("xl/worksheets/") and item.filename.endswith(".xml"):
                data = _BAD_ATTRS.sub(b"", data)
            zout.writestr(item, data)
    return dst


def _read_any(path: Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix.lower() in (".csv", ".txt", ".tsv"):
        return pd.read_csv(path, sep=None, engine="python")
    try:
        return pd.read_excel(path)
    except TypeError:
        with tempfile.TemporaryDirectory() as tmp:
            return pd.read_excel(sanitize_psid_xlsx(path, Path(tmp) / "clean.xlsx"))


def extract_psid(path: Path) -> pd.DataFrame:
    """Return the declared PSID columns from a Data Center extract (xlsx or csv).

    Raises:
        SchemaValidationError: a declared variable is absent, which usually means the Data
            Center cart was built from a different variable list.
    """
    df = _read_any(path)
    df.columns = [str(c).strip().upper() for c in df.columns]
    missing = [c for c in PSID_FIELDS if c not in df.columns]
    if missing:
        raise SchemaValidationError(
            f"PSID extract {Path(path).name} is missing required variables: {missing}. "
            "Rebuild the Data Center cart from the list in SPEC.md section 2.1.")
    out = df[list(PSID_FIELDS)].copy()
    for col in out.columns:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out
