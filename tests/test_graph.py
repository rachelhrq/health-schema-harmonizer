"""SchemaAlignmentGraph structure and the strict-bipartiteness invariant."""
import pytest

from harmonizer.graph import SchemaAlignmentGraph
from harmonizer.models import (
    AlignmentEdge,
    BipartiteViolationError,
    HealthConstruct,
    SurveyVariable,
)

DIAB = HealthConstruct("DiabetesDiagnosis", "chronic", "binary", "ever diagnosed")
INS = HealthConstruct("HealthInsuranceStatus", "access", "binary", "currently covered")
B_DIAB = SurveyVariable("BRFSS", "DIABETE4", "ever told diabetes")
M_DIAB = SurveyVariable("MEPS", "DIABDX_M18", "diabetes diagnosis")
B_INS = SurveyVariable("BRFSS", "_HLTHPL1", "has health plan")


def edge(var, construct, w=0.9, kind="exact"):
    return AlignmentEdge((var,), construct, w, "note", lambda row: None, kind)


@pytest.fixture
def g():
    graph = SchemaAlignmentGraph()
    graph.add_edge(edge(B_DIAB, DIAB, 0.95))
    graph.add_edge(edge(M_DIAB, DIAB, 0.90))
    graph.add_edge(edge(B_INS, INS, 0.80))
    return graph


def test_add_edge_registers_both_directions(g):
    assert [e.survey for e in g.edges_from_variable("BRFSS:DIABETE4")] == ["BRFSS"]
    uids = {e.source_vars[0].uid for e in g.edges_from_construct("DiabetesDiagnosis")}
    assert uids == {"BRFSS:DIABETE4", "MEPS:DIABDX_M18"}


def test_add_edge_auto_registers_nodes(g):
    assert "BRFSS:DIABETE4" in g and "DiabetesDiagnosis" in g


def test_variable_to_variable_edge_raises(g):
    with pytest.raises(BipartiteViolationError):
        g.connect("BRFSS:DIABETE4", "MEPS:DIABDX_M18", 0.9)


def test_construct_to_construct_edge_raises(g):
    with pytest.raises(BipartiteViolationError):
        g.connect("DiabetesDiagnosis", "HealthInsuranceStatus", 0.9)


def test_connect_variable_to_construct_is_allowed(g):
    g.connect("BRFSS:_HLTHPL1", "DiabetesDiagnosis", 0.2, kind="proxy")
    assert any(e.confidence == 0.2 for e in g.edges_from_variable("BRFSS:_HLTHPL1"))


def test_len_counts_every_node(g):
    assert len(g) == 5  # 3 variables + 2 constructs


def test_getitem_returns_node_and_raises_on_unknown(g):
    assert g["BRFSS:DIABETE4"].code == "DIABETE4"
    assert g["DiabetesDiagnosis"].data_type == "binary"
    with pytest.raises(KeyError):
        g["BRFSS:NOPE"]


def test_iter_yields_all_node_uids(g):
    assert len({n.uid for n in g}) == 5


def test_variables_for_filters_by_survey(g):
    got = g.variables_for("DiabetesDiagnosis", survey="MEPS")
    assert [v.uid for v in got] == ["MEPS:DIABDX_M18"]


def test_variables_for_respects_min_confidence(g):
    assert g.variables_for("DiabetesDiagnosis", min_confidence=0.93) == [B_DIAB]
    assert g.variables_for("DiabetesDiagnosis", min_confidence=0.99) == []


def test_constructs_for_variable(g):
    assert [c.construct_id for c in g.constructs_for("BRFSS:_HLTHPL1")] == ["HealthInsuranceStatus"]


def test_duplicate_variable_does_not_split_node(g):
    g.add_edge(edge(SurveyVariable("BRFSS", "DIABETE4", "a different label"), INS, 0.3))
    assert len(g) == 5
    assert len(g.edges_from_variable("BRFSS:DIABETE4")) == 2


def test_surveys_present(g):
    assert g.surveys() == ("BRFSS", "MEPS")


def test_edges_from_unknown_node_is_empty(g):
    assert g.edges_from_variable("PSID:ER99999") == []
