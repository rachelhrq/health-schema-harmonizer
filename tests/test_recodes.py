import ast
from pathlib import Path

import pytest

from crosswave.catalog import Catalog
from crosswave.export import pandas_snippet, plan_rows, to_csv
from crosswave.planner import plan
from crosswave.recodes import RecodeMap, load_recodes

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def real():
    return Catalog.load(ROOT / "data" / "derived", ROOT / "data" / "curated")


@pytest.fixture(scope="module")
def maps(real):
    return load_recodes(ROOT / "data" / "curated" / "recodes.yaml", real)  # validates


def test_every_source_code_mapped(real, maps):
    assert len(maps) >= 4
    for m in maps:
        labels = real.value_labels[m.source_var]
        assert set(m.mapping) == set(labels) and m.citation


def test_unmapped_or_extra_source_code_rejected():
    m = RecodeMap("sex", "GSS:sex", "PSID:ER32000", {"1": "1"}, "cite")
    with pytest.raises(ValueError):
        m.validate_against({"1": "MALE", "2": "FEMALE"})
    with pytest.raises(ValueError):
        RecodeMap("sex", "GSS:sex", "PSID:ER32000", {"1": "1", "2": "2", "7": "7"}, "c") \
            .validate_against({"1": "MALE", "2": "FEMALE"})
    with pytest.raises(ValueError):
        RecodeMap("sex", "GSS:sex", "PSID:ER32000", {"1": "1"}, " ")


def test_curated_pair_resolves_equivalence(real, maps):
    p = plan(real, ["GSS:educ", "PSID:ER30010"], recodes=maps)
    assert not any("no curated equivalence" in r for r in p.reasons)
    assert p.verdict == "caution" and p.recodes  # breaks inside the overlap, not unknown


def test_curated_pair_becomes_safe_when_no_breaks():
    cat = Catalog.load(FIX / "derived", FIX / "curated")
    from types import SimpleNamespace
    rec = [SimpleNamespace(source_var="GSS:educ", target_var="PSID:ER30010")]
    assert plan(cat, ["GSS:educ", "PSID:ER30010"], recodes=rec).verdict == "safe"


def test_export_csv_one_row_per_variable_year(real, maps, tmp_path):
    p = plan(real, ["GSS:educ", "PSID:ER30010"], recodes=maps)
    out = tmp_path / "x.csv"
    to_csv(p, out)
    lines = out.read_text().splitlines()
    rows = plan_rows(p)
    assert lines[0] == "dataset,var_id,year,name,label,verdict" and len(lines) == len(rows) + 1
    keys = [(r["dataset"], r["year"], r["name"]) for r in rows]
    assert len(keys) == len(set(keys))
    assert {r["year"] for r in rows} <= set(p.overlap)


def test_snippet_compiles(real, maps):
    p = plan(real, ["GSS:educ", "PSID:ER30010"], recodes=maps)
    src = pandas_snippet(p)
    compile(src, "x", "exec")
    assert "recode_education" in src and "ER30010" in src
    ast.parse(src)
