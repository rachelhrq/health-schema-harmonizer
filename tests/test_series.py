"""A topic as a series: one survey's variable followed back through its earlier waves."""
import pytest

from harmonizer.graph import SchemaAlignmentGraph
from harmonizer.models import (
    BREAK_THRESHOLD,
    AlignmentEdge,
    HealthConstruct,
    LineageEdge,
    SurveyVariable,
)
from harmonizer.series import Series, SeriesPoint, series_for

C = HealthConstruct("Diabetes", "d", "binary", "d")


def vw(code, wave, survey="BRFSS"):
    return SurveyVariable(survey, code, code, wave=wave)


def base(g, v):
    g.add_edge(AlignmentEdge((v,), C, 0.95, "", lambda row: None))


def succ(g, old, new, w):
    g.add_lineage(LineageEdge(old, new, w, "", "test"))


def chain_graph(weights=(0.9, 1.0, 0.95)):
    g = SchemaAlignmentGraph()
    v = [vw("D3", 2017), vw("D3", 2019), vw("D4", 2021), vw("D4", 2023)]
    base(g, v[3])
    for a, b, w in zip(v, v[1:], weights):
        succ(g, a, b, w)
    return g, v


def test_series_orders_points_by_wave():
    g, v = chain_graph()
    [s] = series_for(g, "Diabetes", "BRFSS")
    assert isinstance(s, Series) and all(isinstance(p, SeriesPoint) for p in s.points)
    assert [p.variable.wave for p in s.points] == [2017, 2019, 2021, 2023]
    assert s.points[0].link is None and s.points[1].link.confidence == 0.9


def test_series_confidence_is_product():
    g, _ = chain_graph((0.9, 1.0, 0.95))
    [s] = series_for(g, "Diabetes", "BRFSS")
    assert s.confidence == pytest.approx(0.9 * 1.0 * 0.95)


def test_series_flags_break():
    g, _ = chain_graph((0.9, BREAK_THRESHOLD - 0.1, 0.95))
    [s] = series_for(g, "Diabetes", "BRFSS")
    assert len(s.breaks) == 1 and s.breaks[0].confidence == BREAK_THRESHOLD - 0.1


def test_variable_without_lineage_gives_one_point_series():
    g = SchemaAlignmentGraph()
    only = vw("D4", 2023)
    base(g, only)
    [s] = series_for(g, "Diabetes", "BRFSS")
    assert [p.variable.uid for p in s.points] == ["BRFSS:D4"]
    assert s.confidence == 1.0 and s.breaks == ()


def test_missing_wave_gives_shorter_series_not_error():
    g = SchemaAlignmentGraph()
    a, b = vw("D4", 2021), vw("D4", 2023)
    base(g, b)
    succ(g, a, b, 0.9)
    [s] = series_for(g, "Diabetes", "BRFSS")
    assert [p.variable.wave for p in s.points] == [2021, 2023]


def test_branching_lineage_gives_multiple_series():
    g = SchemaAlignmentGraph()
    new, old_a, old_b = vw("D4", 2023), vw("DA", 2021), vw("DB", 2021)
    base(g, new)
    succ(g, old_a, new, 0.9)
    succ(g, old_b, new, 0.6)
    series = series_for(g, "Diabetes", "BRFSS")
    assert sorted(s.points[0].variable.code for s in series) == ["DA", "DB"]


def test_construct_with_no_variable_in_that_survey_gives_empty_list():
    g, _ = chain_graph()
    assert series_for(g, "Diabetes", "MEPS") == []
    assert series_for(g, "NoSuchConstruct", "BRFSS") == []


# ---------------------------------------------------------------- real data: MEPS
def _real():
    from harmonizer.mappings import build_graph
    return build_graph()


def test_meps_diabetes_series_runs_2017_to_2023_and_flags_the_redesign():
    [s] = series_for(_real(), "DiabetesDiagnosis", "MEPS")
    assert [p.variable.uid for p in s.points] == [
        "MEPS:DIABDX@2017", "MEPS:DIABDX_M18@2019", "MEPS:DIABDX_M18@2021", "MEPS:DIABDX_M18"]
    assert s.breaks and s.breaks[0].source.uid == "MEPS:DIABDX@2017"
    assert s.confidence < 0.7


def test_meps_cost_barrier_series_starts_in_2019():
    """AFRDCA42 is not in the 2017 codebook (only the unrelated CSAQ item CMNAFF31 is)."""
    [s] = series_for(_real(), "CostBarrierToCare", "MEPS")
    assert [p.variable.wave for p in s.points] == [2019, 2021, 2023]


def test_meps_year_in_name_variables_link_across_waves():
    [s] = series_for(_real(), "HealthInsuranceStatus", "MEPS")
    assert [p.variable.code for p in s.points] == ["INSCOV17", "INSCOV19", "INSCOV21", "INSCOV23"]


def test_nhis_series_covers_2019_2021_2023_with_no_break():
    [s] = series_for(_real(), "DiabetesDiagnosis", "NHIS")
    assert [p.variable.wave for p in s.points] == [2019, 2021, 2023]
    assert s.breaks == () and s.confidence == 1.0


def test_psid_diabetes_series_has_four_waves_and_the_2021_mode_break():
    [s] = series_for(_real(), "DiabetesDiagnosis", "PSID")
    assert [p.variable.code for p in s.points] == ["ER68459", "ER74467", "ER80615", "ER84587"]
    assert [b.source.wave for b in s.breaks] == [2019]
    assert s.confidence == pytest.approx(0.95 * 0.75 * 0.95)


def test_brfss_diabetes_series_follows_the_2019_rename():
    series = series_for(_real(), "DiabetesDiagnosis", "BRFSS")
    [s] = series
    assert [p.variable.code for p in s.points] == ["DIABETE3", "DIABETE4", "DIABETE4", "DIABETE4"]
    assert s.breaks == ()


def test_brfss_insurance_series_flags_the_raw_to_calculated_break():
    series = series_for(_real(), "HealthInsuranceStatus", "BRFSS")
    [plan] = [s for s in series if s.points[-1].variable.code == "_HLTHPL1"]
    assert len(plan.points) == 4
    assert any(b.source.code == "HLTHPLN1" and b.source.wave == 2019 for b in plan.breaks)


def test_brfss_self_rated_health_is_one_clean_series():
    [s] = series_for(_real(), "SelfRatedHealth", "BRFSS")
    assert [p.variable.wave for p in s.points] == [2017, 2019, 2021, 2023] and s.breaks == ()
