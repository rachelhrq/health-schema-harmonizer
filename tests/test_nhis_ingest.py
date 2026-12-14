"""NHIS 2023 Sample Adult: ingest, weights and mappings."""
import json
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from harmonizer.crosswalk import find_crosswalk
from harmonizer.ingest.nhis import NHIS_FIELDS, extract_nhis
from harmonizer.mappings import DEFAULT_MAPPINGS, build_graph, known_gaps
from harmonizer.models import SchemaValidationError

DERIVED = Path(__file__).resolve().parents[1] / "data" / "derived" / "nhis_sample.csv.gz"


def make_zip(tmp_path, columns, rows):
    csv = tmp_path / "adult23.csv"
    pd.DataFrame(rows, columns=columns).to_csv(csv, index=False)
    z = tmp_path / "adult23csv.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(csv, "adult23.csv")
        zf.writestr("readme.txt", "x")
    return z


def test_extract_nhis_has_declared_columns(tmp_path):
    cols = list(NHIS_FIELDS) + ["EXTRA_A"]
    z = make_zip(tmp_path, cols, [[1] * len(cols), [2] * len(cols)])
    df = extract_nhis(z)
    assert list(df.columns) == list(NHIS_FIELDS) and len(df) == 2


def test_extract_nhis_missing_column_raises(tmp_path):
    cols = [c for c in NHIS_FIELDS if c != "DIBEV_A"]
    z = make_zip(tmp_path, cols, [[1] * len(cols)])
    with pytest.raises(SchemaValidationError, match="DIBEV_A"):
        extract_nhis(z)


@pytest.mark.skipif(not DERIVED.exists(), reason="NHIS extract not built")
def test_nhis_weight_sum_is_plausible():
    df = pd.read_csv(DERIVED)
    total = df["WTFA_A"].sum()
    assert 0.7 * 258_000_000 <= total <= 1.3 * 258_000_000


def test_every_nhis_edge_has_citation():
    spec = json.loads(Path(DEFAULT_MAPPINGS).read_text())
    nhis = [e for e in spec["edges"] if e["survey"] == "NHIS"]
    assert len(nhis) >= 9
    assert all(e["citation"].strip() for e in nhis)


def test_nhis_joins_the_graph_and_aligns_directly_with_brfss():
    g = build_graph(DEFAULT_MAPPINGS)
    assert "NHIS" in g.surveys()
    best = {p.target.uid for p in find_crosswalk(g, "BRFSS:DIABETE4", "NHIS")}
    assert "NHIS:DIBEV_A" in best
    assert any(p.target.uid == "NHIS:AGEP_A" and p.is_direct
               for p in find_crosswalk(g, "PSID:ER35104", "NHIS"))


def test_nhis_codes_and_sentinels_are_per_variable():
    spec = json.loads(Path(DEFAULT_MAPPINGS).read_text())
    by = {v["code"]: v for v in spec["variables"] if v["survey"] == "NHIS"}
    assert set(by["DIBEV_A"]["sentinels"]) == {7, 8, 9}
    assert set(by["AGEP_A"]["sentinels"]) == {97, 98, 99}


def test_nhis_spending_gap_is_documented():
    gaps = {(g["survey"], g["construct"]): g for g in known_gaps(DEFAULT_MAPPINGS)}
    assert "searched" in gaps[("NHIS", "OutOfPocketSpending")]["reason"].lower()
