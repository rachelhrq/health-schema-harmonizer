"""Recode: sentinel sanitisation and coercion into each construct's canonical domain."""
import itertools

import pytest

from harmonizer.mappings import DEFAULT_MAPPINGS, build_graph, load_mappings
from harmonizer.recode import sanitize


def test_sanitize_removes_declared_sentinels():
    assert sanitize(7, {7, 9}) is None
    assert sanitize(1, {7, 9}) == 1


def test_sanitize_keeps_a_code_that_is_a_sentinel_elsewhere():
    """9 is 'refused' for DIABETE4 but a real age band for _AGEG5YR."""
    assert sanitize(9, {7, 9}) is None
    assert sanitize(9, {14}) == 9


def test_sanitize_passes_through_none_and_nan():
    assert sanitize(None, {7}) is None
    assert sanitize(float("nan"), {7}) is None


@pytest.fixture(scope="module")
def g():
    return build_graph(DEFAULT_MAPPINGS)


def edge_for(g, construct, survey):
    return next(e for e in g.edges_from_construct(construct) if e.survey == survey)


def test_brfss_diabetes_maps_gestational_and_prediabetes_to_false(g):
    fn = edge_for(g, "DiabetesDiagnosis", "BRFSS").recode_fn
    assert fn({"DIABETE4": 1}) is True
    assert fn({"DIABETE4": 2}) is False
    assert fn({"DIABETE4": 3}) is False
    assert fn({"DIABETE4": 4}) is False
    assert fn({"DIABETE4": 7}) is None
    assert fn({"DIABETE4": 9}) is None


def test_psid_codes_no_as_five_not_two(g):
    """A naive 2 = No assumption would silently turn every PSID 'No' into missing."""
    fn = edge_for(g, "DiabetesDiagnosis", "PSID").recode_fn
    assert fn({"ER84587": 1}) is True
    assert fn({"ER84587": 5}) is False
    assert fn({"ER84587": 2}) is None


def test_meps_insurance_counts_public_only_as_covered(g):
    fn = edge_for(g, "HealthInsuranceStatus", "MEPS").recode_fn
    assert fn({"INSCOV23": 1}) is True
    assert fn({"INSCOV23": 2}) is True
    assert fn({"INSCOV23": 3}) is False


def test_ordinal_passes_the_scale_through(g):
    fn = edge_for(g, "SelfRatedHealth", "BRFSS").recode_fn
    assert [fn({"GENHLTH": v}) for v in (1, 3, 5)] == [1, 3, 5]
    assert fn({"GENHLTH": 7}) is None


def test_composite_or_is_true_if_any_component_is_true(g):
    fn = edge_for(g, "CoronaryHeartDisease", "MEPS").recode_fn
    assert fn({"MIDX": 2, "CHDDX": 2, "ANGIDX": 1}) is True
    assert fn({"MIDX": 2, "CHDDX": 2, "ANGIDX": 2}) is False


def test_composite_or_is_none_only_when_every_component_is_missing(g):
    fn = edge_for(g, "CoronaryHeartDisease", "MEPS").recode_fn
    assert fn({"MIDX": -1, "CHDDX": -1, "ANGIDX": -1}) is None
    assert fn({"MIDX": -1, "CHDDX": 2, "ANGIDX": -8}) is False
    assert fn({"MIDX": -1, "CHDDX": 1, "ANGIDX": -8}) is True


def test_money_rejects_negatives_and_keeps_zero(g):
    fn = edge_for(g, "OutOfPocketSpending", "MEPS").recode_fn
    assert fn({"TOTSLF23": 0}) == 0.0
    assert fn({"TOTSLF23": 1234.5}) == 1234.5
    assert fn({"TOTSLF23": -7}) is None


def test_unknown_code_is_missing_not_a_guess(g):
    fn = edge_for(g, "AsthmaDiagnosis", "BRFSS").recode_fn
    assert fn({"ASTHMA3": 42}) is None


def test_absent_column_is_missing_not_an_error(g):
    assert edge_for(g, "AsthmaDiagnosis", "BRFSS").recode_fn({}) is None


# --- falsification clause 3 --------------------------------------------------
def test_no_sentinel_escapes_any_recode(g):
    """Every edge, fed every documented code and every sentinel, stays in its domain."""
    spec = load_mappings(DEFAULT_MAPPINGS)
    by_code = {(v["survey"], v["code"]): v for v in spec["variables"]
               if v.get("wave", 2023) == 2023}  # earlier waves carry no recodes
    for edge in {id(e): e for cid in g.constructs for e in g.edges_from_construct(cid)}.values():
        metas = [by_code[(edge.survey, v.code)] for v in edge.source_vars]
        domains = [sorted({int(float(k)) for k in m["value_labels"]} |
                          {int(s) for s in m["sentinels"]} | {0, -1, 7, 9, 99}) for m in metas]
        for combo in itertools.product(*domains):
            row = {m["code"]: val for m, val in zip(metas, combo)}
            out = edge.recode_fn(row)
            assert edge.construct.validate(out), (
                f"{edge} returned {out!r} for {row}, outside the canonical domain")
            for m, val in zip(metas, combo):
                if out is not None and val in set(m["sentinels"]):
                    assert out is not val, f"sentinel {val} escaped from {m['code']}"
