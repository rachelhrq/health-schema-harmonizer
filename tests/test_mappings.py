"""The shipped mapping table must build a valid graph and agree with the real extracts."""
import json
from pathlib import Path

import pandas as pd
import pytest

from harmonizer.mappings import DEFAULT_MAPPINGS, build_graph, load_mappings
from harmonizer.models import SchemaValidationError

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"


@pytest.fixture(scope="module")
def spec():
    return load_mappings(DEFAULT_MAPPINGS)


@pytest.fixture(scope="module")
def g():
    return build_graph(DEFAULT_MAPPINGS)


def test_nine_constructs_present(spec):
    assert len(spec["constructs"]) == 9


def test_every_edge_names_a_declared_construct_and_variables(spec, g):
    codes = {(v["survey"], v["code"]) for v in spec["variables"]}
    ids = {c["construct_id"] for c in spec["constructs"]}
    for e in spec["edges"]:
        assert e["construct"] in ids, e
        for code in e["source_vars"]:
            assert (e["survey"], code) in codes, (e["survey"], code)


def test_every_edge_has_a_citation_and_notes(spec):
    for e in spec["edges"]:
        assert e.get("citation"), e
        assert e.get("notes"), e


def test_confidences_are_in_the_open_unit_interval(spec):
    assert all(0.0 < e["confidence"] <= 1.0 for e in spec["edges"])


def test_graph_is_bipartite_and_populated(g):
    assert len(g) == 9 + len(g.variables)
    assert g.surveys() == ("PSID", "BRFSS", "MEPS")


def test_psid_has_no_cost_barrier_variable(g):
    assert g.variables_for("CostBarrierToCare", survey="PSID") == []
    assert g.variables_for("CostBarrierToCare", survey="BRFSS")


def test_brfss_has_no_spending_variable(g):
    assert g.variables_for("OutOfPocketSpending", survey="BRFSS") == []


def test_known_gaps_match_the_graph(spec, g):
    for gap in spec["known_gaps"]:
        assert g.variables_for(gap["construct"], survey=gap["survey"]) == []
        assert gap["reason"]


def test_family_level_psid_variables_declare_their_unit(g):
    assert g["PSID:ER84931"].unit_of_analysis == "family"
    assert g["BRFSS:_HLTHPL1"].unit_of_analysis == "person"


def test_malformed_mapping_file_raises(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"constructs": [], "variables": [],
                               "edges": [{"construct": "Nope", "survey": "BRFSS",
                                          "source_vars": ["X"], "confidence": 0.5,
                                          "recode": {"kind": "money", "on": "X"}}]}))
    with pytest.raises(SchemaValidationError):
        build_graph(bad)


# --- the mapping table against the data it claims to describe ----------------
@pytest.mark.parametrize("survey,file", [("BRFSS", "brfss_sample.csv.gz"),
                                         ("MEPS", "meps_sample.csv.gz"),
                                         ("PSID", "psid_sample.csv.gz")])
def test_no_undocumented_codes_in_the_real_extracts(spec, survey, file):
    """Every observed value is either a documented label or a declared sentinel."""
    path = DERIVED / file
    if not path.exists():
        pytest.skip(f"{file} not built yet")
    df = pd.read_csv(path)
    declared = {v["code"]: v for v in spec["variables"] if v["survey"] == survey}
    offenders = {}
    for code, meta in declared.items():
        if code not in df.columns or not meta["value_labels"] or meta.get("quantitative"):
            continue  # quantitative variables document only their special codes
        allowed = {float(k) for k in meta["value_labels"]} | {float(s) for s in meta["sentinels"]}
        seen = {float(x) for x in df[code].dropna().unique()}
        extra = sorted(seen - allowed)
        if extra:
            offenders[code] = extra
    assert not offenders, f"{survey} values absent from the mapping table: {offenders}"
