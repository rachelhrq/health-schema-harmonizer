"""Build small committed metadata files in data/derived/ from raw downloads in data/raw/.

Usage:
    python scripts/build_derived.py --gss     # GSS cumulative Stata file -> gss_vars.json
    python scripts/build_derived.py --psid    # PSID cross-year index -> psid_lineage.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"


def build_gss() -> None:
    from crosswave.ingest_gss import extract_gss_metadata
    dta = next((RAW / "gss").glob("*.dta"))
    rows = extract_gss_metadata(dta)
    DERIVED.mkdir(parents=True, exist_ok=True)
    (DERIVED / "gss_vars.json").write_text(json.dumps(rows, separators=(",", ":")))
    years = sorted({y for r in rows for y in r["years"]})
    print(f"GSS: {len(rows)} variables, {len(years)} survey years "
          f"({years[0]}–{years[-1]}) from {dta.name}")


def build_psid() -> None:
    from crosswave.ingest_psid import parse_crosswalk, parse_label_file
    labels = parse_label_file(RAW / "psid" / "IND2023ER.do")
    series = parse_crosswalk(RAW / "psid" / "psid.xlsx", labels)
    DERIVED.mkdir(parents=True, exist_ok=True)
    (DERIVED / "psid_lineage.json").write_text(json.dumps(series, separators=(",", ":")))
    n_waves = sum(len(s["waves"]) for s in series)
    print(f"PSID: {len(series)} series, {n_waves} wave-variables")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gss", action="store_true")
    p.add_argument("--psid", action="store_true")
    a = p.parse_args()
    if not (a.gss or a.psid):
        p.error("choose --gss and/or --psid")
    if a.gss:
        build_gss()
    if a.psid:
        build_psid()
