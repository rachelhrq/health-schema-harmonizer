from pathlib import Path

from crosswave.baseline import flat_search
from crosswave.catalog import Catalog

FIX = Path(__file__).parent / "fixtures"
CUR = Path(__file__).resolve().parents[1] / "data" / "curated"


def _cat():
    return Catalog.load(FIX / "derived", FIX / "curated")


def test_label_drift_recovered_by_lineage():
    cat = _cat()
    via = {h.variable.var_id: h.via for h in cat.search("relation reference person")}
    assert via["PSID:ER34503"] == "direct"
    assert via["PSID:ER30003"] == "lineage"  # 1968 wording is "RELATIONSHIP TO HEAD"
    assert "PSID:ER30003" not in flat_search(cat.variables.values(), "relation reference person")


def test_concept_bridges_datasets():
    hits = {h.variable.var_id: h.via for h in _cat().search("school completed")}
    assert hits["GSS:educ"] == "direct"
    assert hits["PSID:ER30010"] == "concept"


def test_concept_name_query_returns_both_datasets():
    ds = {h.variable.dataset for h in _cat().search("education")}
    assert ds == {"GSS", "PSID"}


def test_search_empty_query_returns_nothing():
    assert _cat().search("") == [] and _cat().search("the of") == []


def test_lineage_row_with_gaps_has_only_asked_waves():
    cat = _cat()
    assert [v.coverage.years for v in cat.lineage("PSID:ER30200")] == [[1969], [1975]]


def test_never_asked_variable_dropped(tmp_path):
    import json, shutil
    d = tmp_path / "d"; shutil.copytree(FIX / "derived", d)
    g = json.loads((d / "gss_vars.json").read_text())
    g.append({"name": "ghost", "label": "NEVER ASKED", "years": [], "value_labels": {}})
    (d / "gss_vars.json").write_text(json.dumps(g))
    assert "GSS:ghost" not in Catalog.load(d, FIX / "curated").variables


def test_breaks_loaded_with_citations():
    cat = Catalog.load(FIX / "derived", CUR)
    assert cat.breaks and all(b.citation.strip() for b in cat.breaks)
    assert {b.dataset for b in cat.breaks} == {"GSS", "PSID"}
