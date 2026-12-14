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


# ---------------------------------------------------------------- lineage and derivation
from harmonizer.models import DerivationEdge, LineageEdge  # noqa: E402


def _bv(code, wave, survey="BRFSS"):
    from harmonizer.models import SurveyVariable
    return SurveyVariable(survey, code, "label", wave=wave)


def _bc(cid):
    from harmonizer.models import HealthConstruct
    return HealthConstruct(cid, "d", "binary", cid)


def test_add_lineage_registers_nodes_and_indexes_both_directions():
    g = SchemaAlignmentGraph()
    old, new = _bv("DIABETE3", 2017), _bv("DIABETE4", 2023)
    edge = g.add_lineage(LineageEdge(old, new, 0.9, "", "c"))
    assert old.uid in g.variables and new.uid in g.variables
    assert g.lineage_from(old.uid) == [edge]
    assert g.lineage_to(new.uid) == [edge]
    assert g.lineage_from(new.uid) == [] and g.lineage_to(old.uid) == []


def test_add_derivation_is_directed():
    g = SchemaAlignmentGraph()
    a, b = _bc("AgeYears"), _bc("AgeBand5")
    edge = g.add_derivation(DerivationEdge(a, b, 1.0, "", lambda v: v))
    assert "AgeYears" in g.constructs and "AgeBand5" in g.constructs
    assert g.derivations_from("AgeYears") == [edge]
    assert g.derivations_from("AgeBand5") == []


def test_connect_still_rejects_variable_to_variable():
    g = SchemaAlignmentGraph()
    g.add_variable(_bv("A", 2023))
    g.add_variable(_bv("B", 2023, "MEPS"))
    with pytest.raises(BipartiteViolationError):
        g.connect("BRFSS:A", "MEPS:B", 0.9)


def test_lineage_does_not_create_alignment_edges():
    g = SchemaAlignmentGraph()
    g.add_lineage(LineageEdge(_bv("A", 2017), _bv("A", 2023), 1.0, "", "c"))
    assert g.edges_from_variable("BRFSS:A") == []
    assert g.edges_from_variable("BRFSS:A@2017") == []
