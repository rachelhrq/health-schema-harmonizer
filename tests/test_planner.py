import json
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

import pytest

from crosswave.catalog import Catalog
from crosswave.models import Coverage
from crosswave.planner import assess_range, plan

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def real():
    return Catalog.load(ROOT / "data" / "derived", ROOT / "data" / "curated")


@pytest.fixture()
def fix():
    return Catalog.load(FIX / "derived", FIX / "curated")


def test_range_spanning_break_never_safe(real):
    """Falsification test: no GSS year pair straddling a registry break may be 'safe'."""
    years = real.coverage_of("GSS:educ").years
    gss_breaks = [b for b in real.breaks if b.dataset == "GSS"]
    assert gss_breaks
    checked = 0
    for b in gss_breaks:
        for a, z in combinations(years, 2):
            if a < b.year <= z:
                verdict, brks = assess_range(real, "GSS:educ", Coverage([a, z]))
                assert verdict != "safe" and b in brks, (a, z, b.year)
                checked += 1
    assert checked > 50


def test_range_inside_one_segment_is_safe(real):
    assert assess_range(real, "GSS:educ", Coverage([2006, 2008, 2016]))[0] == "safe"
    assert assess_range(real, "GSS:educ", Coverage([1977, 1980, 2000]))[0] == "safe"


def test_lineage_matches_crosswalk(real):
    """Falsification test: graph lineage == the Cross-Year Index row, for every series."""
    rows = json.loads((ROOT / "data" / "derived" / "psid_lineage.json").read_text())
    seen, bad = set(), []
    for s in rows:
        names = [w["name"].upper() for w in s["waves"]]
        if any(n in seen for n in names):  # ER name reused by an earlier series: first wins
            continue
        seen.update(names)
        if [v.name for v in real.lineage(f"PSID:{names[0]}")] != names:
            bad.append(s["series_id"])
    assert not bad, bad[:5]


def test_no_overlap_is_unverified(fix):
    p = plan(fix, ["PSID:ER30200", "GSS:degree"])  # PSID 1969,1975 vs GSS 1972,2018,2021
    assert not p.overlap
    assert p.verdict == "unverified" and "no overlapping years" in p.reasons


def test_overlap_is_intersection_of_lineage_coverages(fix):
    assert plan(fix, ["PSID:ER30010", "GSS:educ"]).overlap == Coverage([1972])


def test_unknown_pair_is_unverified(fix):
    p = plan(fix, ["GSS:educ", "PSID:ER30010"])
    assert p.verdict != "safe"
    assert any("no curated equivalence" in r for r in p.reasons)


def test_curated_pair_with_no_breaks_is_safe(fix):
    rec = [SimpleNamespace(source_var="GSS:educ", target_var="PSID:ER30010")]
    p = plan(fix, ["GSS:educ", "PSID:ER30010"], recodes=rec)
    assert p.overlap == Coverage([1972]) and p.verdict == "safe"


def test_segments_split_at_breaks(fix):
    p = plan(fix, ["GSS:educ"])  # GSS years 1972..2022 with a 2021 break in the fixture
    segs = p.segments["GSS:educ"]
    assert [s.years for s in segs] == [[1972, 1974, 2016, 2018], [2021, 2022]]
    assert p.verdict == "caution"


def test_reasons_carry_citations(fix):
    p = plan(fix, ["GSS:educ"])
    assert p.citations == ["fixture"] and "[fixture]" in p.reasons[0]
