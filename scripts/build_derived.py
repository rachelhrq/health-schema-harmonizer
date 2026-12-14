"""Turn the raw survey downloads in data/raw/ into small committed extracts.

Each survey keeps only the columns named in the data contract and is written to
data/derived/<survey>_sample.csv.gz, so the test suite and the Streamlit app run offline
from a clean clone with no credentials and no multi-gigabyte downloads.

Usage:
    python scripts/build_derived.py --brfss --meps --psid
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"

#: 2023 US civilian non-institutionalised adult population, for a sanity check on the
#: BRFSS final weight. A weight column that does not sum near this is the wrong column.
US_ADULTS_2023 = 258_000_000


def _write(df, name: str) -> Path:
    DERIVED.mkdir(parents=True, exist_ok=True)
    out = DERIVED / f"{name}_sample.csv.gz"
    df.to_csv(out, index=False, compression="gzip")
    print(f"{name.upper():6s} {len(df):>7,} rows x {df.shape[1]:>2} cols -> "
          f"{out.name} ({out.stat().st_size/1e6:.1f} MB)")
    return out


def build_brfss() -> None:
    from harmonizer.ingest.brfss import extract_brfss
    src = next(p for p in RAW.iterdir() if p.name.strip().upper() == "LLCP2023.ASC")
    df = extract_brfss(src)
    total = df["_LLCPWT"].sum()
    ratio = total / US_ADULTS_2023
    print(f"       weight sum {total:,.0f} = {ratio:.2f}x US adults", end="")
    if not 0.7 <= ratio <= 1.3:
        raise SystemExit(f"\nABORT: _LLCPWT at the declared offset sums to {total:,.0f}, "
                         "which is not a plausible population total - wrong column.")
    print(" OK")
    _write(df, "brfss")


def build_meps() -> None:
    from harmonizer.ingest.meps import extract_meps
    _write(extract_meps(RAW / "h251.xlsx"), "meps")


def build_psid() -> None:
    from harmonizer.ingest.psid import extract_psid
    candidates = sorted(RAW.glob("J*.xlsx")) + sorted(RAW.glob("J*.csv"))
    if not candidates:
        raise SystemExit("no PSID Data Center extract (J*.xlsx / J*.csv) in data/raw/")
    last_error = None
    for path in reversed(candidates):
        try:
            _write(extract_psid(path), "psid")
            return
        except Exception as exc:  # try an older export if the newest is the wrong cart
            last_error = exc
    raise SystemExit(f"no usable PSID extract. Last error: {last_error}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("brfss", "meps", "psid"):
        p.add_argument(f"--{flag}", action="store_true")
    a = p.parse_args()
    if not any([a.brfss, a.meps, a.psid]):
        p.error("choose at least one of --brfss --meps --psid")
    if a.brfss:
        build_brfss()
    if a.meps:
        build_meps()
    if a.psid:
        build_psid()
