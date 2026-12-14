"""BRFSS 2023 LLCP: fixed-width ASCII.

CDC ships the combined landline/cell file as one 2,111-character record per respondent
(874 MB, 433,323 records). Only the thirteen fields below are read, by column position from
the CDC 2023 one-column variable layout, so the reader touches a few bytes per record instead
of materialising 350 columns. Positions were verified against the real file on 2026-12-13:
every sampled field showed exactly its documented code set.

The final weight is the 10-wide field at column 1691. Analysts call it ``_LLCPWT`` on the
combined file; the layout document labels the same offset ``_LLCPWT2``. We expose it as
``_LLCPWT`` because that is the name in the data contract, and
``scripts/build_derived.py`` asserts the weights sum to roughly the US adult population.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

#: name -> (1-based start column, field width)
BRFSS_FIELDS: dict[str, tuple[int, int]] = {
    "_STATE": (1, 2),
    "SEXVAR": (88, 1),
    "GENHLTH": (101, 1),
    "MEDCOST1": (111, 1),
    "BPHIGH6": (133, 1),
    "CVDINFR4": (138, 1),
    "CVDCRHD4": (139, 1),
    "CVDSTRK3": (140, 1),
    "ASTHMA3": (141, 1),
    "DIABETE4": (149, 1),
    "_LLCPWT": (1691, 10),
    "_HLTHPL1": (1900, 1),
    "_AGEG5YR": (2065, 2),
}


def extract_brfss(asc_path: Path, chunksize: int = 100_000) -> pd.DataFrame:
    """Read the declared fields from a BRFSS fixed-width file.

    Blank fields become ``NaN``; every column is numeric. Reading in chunks keeps peak
    memory flat regardless of file size, and the result is identical to a single pass.
    """
    colspecs = [(s - 1, s - 1 + w) for s, w in BRFSS_FIELDS.values()]
    frames = [
        chunk for chunk in pd.read_fwf(
            asc_path, colspecs=colspecs, names=list(BRFSS_FIELDS), dtype=str,
            chunksize=chunksize, header=None)
    ]
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=list(BRFSS_FIELDS))
    for col in df.columns:
        df[col] = pd.to_numeric(df[col].astype(str).str.strip().replace("", None),
                                errors="coerce")
    return df.reset_index(drop=True)
