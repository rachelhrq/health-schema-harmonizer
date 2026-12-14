"""Invariants for the harmonizer domain model."""
import pytest

from harmonizer.models import (
    AlignmentEdge,
    HealthConstruct,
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
