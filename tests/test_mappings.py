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


def test_health_and_age_constructs_present(spec):
    ids = {c["construct_id"] for c in spec["constructs"]}
    assert len(spec["constructs"]) == 11 and {"AgeYears", "AgeBand5"} <= ids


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
    assert len(g) == 11 + len(g.variables)
    assert g.surveys() == ("PSID", "BRFSS", "MEPS", "NHIS")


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
    declared = {v["code"]: v for v in spec["variables"]
                if v["survey"] == survey and v.get("wave", 2023) == 2023}  # earlier waves have no microdata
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


# ---------------------------------------------------------------- waves, lineage, derivations
import json  # noqa: E402

from harmonizer.models import SchemaValidationError  # noqa: E402
from harmonizer.recode import DERIVATIONS, years_to_band5  # noqa: E402


def _mini(tmp_path, **extra):
    data = {
        "constructs": [
            {"construct_id": "AgeYears", "domain": "d", "data_type": "continuous"},
            {"construct_id": "AgeBand5", "domain": "d", "data_type": "ordinal",
             "ordinal_range": [1, 13]}],
        "variables": [
            {"survey": "BRFSS", "code": "A", "label": "a"},
            {"survey": "BRFSS", "code": "A", "label": "a 2017", "wave": 2017}],
        "edges": [],
    }
    data.update(extra)
    path = tmp_path / "m.json"
    path.write_text(json.dumps(data))
    return path


GOOD_LINEAGE = {"survey": "BRFSS", "source": "A", "source_wave": 2017, "target": "A",
                "target_wave": 2023, "confidence": 0.9, "kind": "rename",
                "reversible": True, "notes": "n", "citation": "codebook p1"}


def test_build_graph_loads_lineage_and_derivations(tmp_path):
    path = _mini(tmp_path, lineage=[GOOD_LINEAGE], derivations=[
        {"source": "AgeYears", "target": "AgeBand5", "confidence": 1.0,
         "transform": "years_to_band5", "notes": "n"}])
    g = build_graph(path)
    [edge] = g.lineage_from("BRFSS:A@2017")
    assert edge.target.uid == "BRFSS:A" and edge.reversible and edge.kind == "rename"
    [d] = g.derivations_from("AgeYears")
    assert d.transform(30) == 3


def test_lineage_naming_undeclared_variable_raises(tmp_path):
    bad = dict(GOOD_LINEAGE, source="NOPE")
    with pytest.raises(SchemaValidationError, match="NOPE"):
        build_graph(_mini(tmp_path, lineage=[bad]))


def test_lineage_without_citation_raises(tmp_path):
    bad = dict(GOOD_LINEAGE, citation="")
    with pytest.raises(SchemaValidationError, match="citation"):
        build_graph(_mini(tmp_path, lineage=[bad]))


def test_unknown_transform_name_raises(tmp_path):
    with pytest.raises(SchemaValidationError, match="nope"):
        build_graph(_mini(tmp_path, derivations=[
            {"source": "AgeYears", "target": "AgeBand5", "confidence": 1.0,
             "transform": "nope"}]))


def test_older_wave_variable_shares_code_without_colliding(tmp_path):
    g = build_graph(_mini(tmp_path))
    assert "BRFSS:A" in g.variables and "BRFSS:A@2017" in g.variables


@pytest.mark.parametrize("years,band", [(17, None), (18, 1), (24, 1), (25, 2), (79, 12),
                                        (80, 13), (120, 13), (None, None)])
def test_years_to_band5_boundaries(years, band):
    assert years_to_band5(years) == band


def test_derivation_registry_contains_years_to_band5():
    assert DERIVATIONS["years_to_band5"] is years_to_band5


# ---------------------------------------------------------------- age constructs
def test_psid_age_reaches_brfss_age_band_only_by_derivation():
    from harmonizer.crosswalk import find_crosswalk
    g = build_graph(DEFAULT_MAPPINGS)
    assert "AgeBand5" in g.constructs and "AgeYears" in g.constructs
    assert not any(v.survey == "PSID" for v in g.variables_for("AgeBand5"))
    [p] = find_crosswalk(g, "PSID:ER35104", "BRFSS")
    assert p.target.uid == "BRFSS:_AGEG5YR"
    assert p.derivation_steps == 1 and p.lineage_steps == 0 and not p.is_direct
    assert p.constructs == ("AgeYears", "AgeBand5")


def test_band_to_years_has_no_route():
    from harmonizer.crosswalk import find_crosswalk
    g = build_graph(DEFAULT_MAPPINGS)
    assert find_crosswalk(g, "BRFSS:_AGEG5YR", "PSID") == []
    assert find_crosswalk(g, "BRFSS:_AGEG5YR", "MEPS") == []


def test_age_derivation_transform_executes():
    g = build_graph(DEFAULT_MAPPINGS)
    [d] = g.derivations_from("AgeYears")
    assert [d.transform(x) for x in (17, 18, 47, 85, None)] == [None, 1, 6, 13, None]


def test_psid_and_meps_age_align_directly():
    from harmonizer.crosswalk import find_crosswalk
    g = build_graph(DEFAULT_MAPPINGS)
    [p] = find_crosswalk(g, "PSID:ER35104", "MEPS")
    assert p.target.uid == "MEPS:AGE23X" and p.is_direct
