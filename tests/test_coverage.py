"""Coverage and blind-spot matrix: one pass over construct_to_vars."""
import pytest

from harmonizer.coverage import blind_spots, coverage_matrix, matrix_frame
from harmonizer.mappings import DEFAULT_MAPPINGS, build_graph, known_gaps
from harmonizer.models import SURVEYS


@pytest.fixture(scope="module")
def m():
    return coverage_matrix(build_graph(DEFAULT_MAPPINGS), known_gaps(DEFAULT_MAPPINGS))


def test_every_construct_survey_cell_exists(m):
    assert len(m) == 11 * len(SURVEYS)


def test_exact_cell_names_its_variable(m):
    cell = m[("DiabetesDiagnosis", "BRFSS")]
    assert cell.status == "exact"
    assert cell.variables == ("BRFSS:DIABETE4",)


def test_composite_cell_lists_every_source(m):
    cell = m[("CoronaryHeartDisease", "MEPS")]
    assert cell.status == "composite"
    assert set(cell.variables) == {"MEPS:MIDX", "MEPS:CHDDX", "MEPS:ANGIDX"}


def test_proxy_cell_is_not_reported_as_exact(m):
    assert m[("HealthInsuranceStatus", "PSID")].status == "proxy"
    assert m[("CoronaryHeartDisease", "PSID")].status == "proxy"


def test_construct_absent_from_a_survey_is_missing_not_blank(m):
    cell = m[("CostBarrierToCare", "PSID")]
    assert cell.status == "missing"
    assert cell.variables == ()
    assert cell.best_confidence == 0.0
    assert "no item" in cell.note.lower() or "no " in cell.note.lower()


def test_documented_gap_carries_its_evidence(m):
    assert "Cross-Year Index" in m[("CostBarrierToCare", "PSID")].note


def test_blind_spots_lists_exactly_the_missing_cells(m):
    found = {(c.construct_id, c.survey) for c in blind_spots(m)}
    assert ("CostBarrierToCare", "PSID") in found
    assert ("OutOfPocketSpending", "BRFSS") in found
    assert all(m[k].status == "missing" for k in found)


def test_matrix_frame_is_constructs_by_surveys(m):
    df = matrix_frame(m)
    assert list(df.columns) == list(SURVEYS)
    assert df.loc["CostBarrierToCare", "PSID"] == "missing"
    assert len(df) == 11
