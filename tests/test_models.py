"""Invariants for the harmonizer domain model."""
import pytest

from harmonizer.models import (
    AlignmentEdge,
    HealthConstruct,
    SURVEYS,
    SchemaValidationError,
    SurveyVariable,
)


def var(survey="BRFSS", code="DIABETE4", **kw):
    kw.setdefault("label", "ever told diabetes")
    return SurveyVariable(survey=survey, code=code, **kw)


BINARY = HealthConstruct("DiabetesDiagnosis", "chronic_condition", "binary", "ever diagnosed")
ORDINAL = HealthConstruct("SelfRatedHealth", "general", "ordinal", "1 excellent..5 poor",
                          ordinal_range=(1, 5))
CONT = HealthConstruct("OutOfPocketSpending", "utilization", "continuous", "annual OOP dollars")


def test_uid_is_survey_colon_code():
    assert var().uid == "BRFSS:DIABETE4"


def test_unknown_survey_rejected():
    with pytest.raises(SchemaValidationError):
        var(survey="NHANES")


def test_blank_code_rejected():
    with pytest.raises(SchemaValidationError):
        var(code="  ")


def test_variables_hash_and_compare_by_uid():
    assert var(label="x") == var(label="y")
    assert len({var(label="x"), var(label="y")}) == 1


@pytest.mark.parametrize("bad", [0.0, -0.2, 1.01, 2.0])
def test_confidence_outside_zero_to_one_rejected(bad):
    with pytest.raises(SchemaValidationError):
        AlignmentEdge((var(),), BINARY, bad, "n", lambda row: None)


def test_sources_must_share_one_survey():
    with pytest.raises(SchemaValidationError):
        AlignmentEdge((var(survey="BRFSS"), var(survey="MEPS", code="DIABDX_M18")),
                      BINARY, 0.9, "n", lambda row: None)


def test_edge_requires_at_least_one_source():
    with pytest.raises(SchemaValidationError):
        AlignmentEdge((), BINARY, 0.9, "n", lambda row: None)


def test_edge_survey_property():
    assert AlignmentEdge((var(),), BINARY, 1.0, "n", lambda row: None).survey == "BRFSS"


@pytest.mark.parametrize("value,ok", [(True, True), (False, True), (None, True),
                                      (1, False), ("yes", False)])
def test_binary_canonical_domain(value, ok):
    assert BINARY.validate(value) is ok


@pytest.mark.parametrize("value,ok", [(1, True), (5, True), (None, True),
                                      (0, False), (6, False), (True, False), (2.5, False)])
def test_ordinal_canonical_domain(value, ok):
    assert ORDINAL.validate(value) is ok


@pytest.mark.parametrize("value,ok", [(0.0, True), (12.5, True), (None, True),
                                      (-1.0, False), (True, False)])
def test_continuous_canonical_domain(value, ok):
    assert CONT.validate(value) is ok


def test_ordinal_requires_range():
    with pytest.raises(SchemaValidationError):
        HealthConstruct("X", "d", "ordinal", "no range given")


def test_unknown_data_type_rejected():
    with pytest.raises(SchemaValidationError):
        HealthConstruct("X", "d", "categorical", "not supported")


# ---------------------------------------------------------------- waves and new edges
from harmonizer.models import (  # noqa: E402
    BASE_WAVE,
    BREAK_THRESHOLD,
    WAVES,
    DerivationEdge,
    LineageEdge,
)


def _wv(code, wave, survey="BRFSS"):
    return SurveyVariable(survey, code, "label", wave=wave)


def test_waves_and_base_wave():
    assert WAVES == (2017, 2019, 2021, 2023)
    assert BASE_WAVE == 2023
    assert "NHIS" in SURVEYS


def test_uid_omits_base_wave():
    assert _wv("DIABETE4", 2023).uid == "BRFSS:DIABETE4"


def test_uid_includes_other_wave():
    assert _wv("DIABETE3", 2017).uid == "BRFSS:DIABETE3@2017"


def test_unknown_wave_rejected():
    with pytest.raises(SchemaValidationError):
        _wv("X", 2018)


def test_same_code_in_different_waves_is_two_nodes():
    assert _wv("X", 2017) != _wv("X", 2019)


def test_lineage_must_stay_in_one_survey():
    with pytest.raises(SchemaValidationError):
        LineageEdge(_wv("A", 2017, "BRFSS"), _wv("A", 2019, "MEPS"), 1.0, "", "c")


def test_lineage_must_move_forward_in_time():
    with pytest.raises(SchemaValidationError):
        LineageEdge(_wv("A", 2019), _wv("A", 2017), 1.0, "", "c")
    with pytest.raises(SchemaValidationError):
        LineageEdge(_wv("A", 2019), _wv("B", 2019), 1.0, "", "c")


@pytest.mark.parametrize("w", [0.0, -0.1, 1.01])
def test_lineage_confidence_bounds(w):
    with pytest.raises(SchemaValidationError):
        LineageEdge(_wv("A", 2017), _wv("A", 2019), w, "", "c")


def test_lineage_is_break_below_threshold():
    ok = LineageEdge(_wv("A", 2017), _wv("A", 2019), BREAK_THRESHOLD, "", "c")
    bad = LineageEdge(_wv("A", 2019), _wv("A", 2021), BREAK_THRESHOLD - 0.01, "", "c")
    assert not ok.is_break and bad.is_break
    assert ok.reversible is False


def _con(cid):
    return HealthConstruct(cid, "d", "binary", cid)


def test_derivation_rejects_self_loop():
    with pytest.raises(SchemaValidationError):
        DerivationEdge(_con("A"), _con("A"), 1.0, "", lambda v: v)


@pytest.mark.parametrize("w", [0.0, 1.5])
def test_derivation_confidence_bounds(w):
    with pytest.raises(SchemaValidationError):
        DerivationEdge(_con("A"), _con("B"), w, "", lambda v: v)
