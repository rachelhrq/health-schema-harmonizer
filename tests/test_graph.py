import pytest
from crosswave.graph import Graph, MEASURES, NEXT_WAVE
from crosswave.models import Concept, Coverage, Variable


def _v(ds, name, year, series="S1"):
    return Variable(f"{ds}:{name}", ds, name, name, Coverage([year]), series)


def _chain():
    g = Graph()
    vs = [_v("PSID", "ER1", 1968), _v("PSID", "ER2", 1969), _v("PSID", "ER3", 1970)]
    for v in vs:
        g.add_vertex(v.var_id, "variable", v)
    g.add_edge("PSID:ER1", "PSID:ER2", NEXT_WAVE)
    g.add_edge("PSID:ER2", "PSID:ER3", NEXT_WAVE)
    return g, vs


def test_lineage_from_middle_returns_full_chain():
    g, vs = _chain()
    assert [v.name for v in g.lineage("PSID:ER2")] == ["ER1", "ER2", "ER3"]


def test_next_wave_must_increase_year():
    g, _ = _chain()
    with pytest.raises(ValueError):
        g.add_edge("PSID:ER3", "PSID:ER1", NEXT_WAVE)


def test_next_wave_rejects_cross_dataset():
    g, _ = _chain()
    other = _v("GSS", "educ", 1990)
    g.add_vertex(other.var_id, "variable", other)
    with pytest.raises(ValueError):
        g.add_edge("PSID:ER3", "GSS:educ", NEXT_WAVE)


def test_measures_only_variable_to_concept():
    g, _ = _chain()
    c = Concept("education", "Education", ("education",))
    g.add_vertex("concept:education", "concept", c)
    g.add_edge("PSID:ER1", "concept:education", MEASURES, 0.5)
    with pytest.raises(ValueError):
        g.add_edge("concept:education", "PSID:ER1", MEASURES)
    with pytest.raises(ValueError):
        g.add_edge("PSID:ER1", "PSID:ER2", MEASURES)


def test_concept_members_respects_min_weight():
    g, vs = _chain()
    g.add_vertex("concept:x", "concept", Concept("x", "X", ("x",)))
    g.add_edge("PSID:ER1", "concept:x", MEASURES, 0.3)
    g.add_edge("PSID:ER2", "concept:x", MEASURES, 0.9)
    assert [v.name for v in g.concept_members("concept:x", 0.5)] == ["ER2"]
    assert len(g.concept_members("concept:x")) == 2


def test_no_cycles_possible():
    g, _ = _chain()
    with pytest.raises(ValueError):
        g.add_edge("PSID:ER3", "PSID:ER2", NEXT_WAVE)
    with pytest.raises(ValueError):
        g.add_edge("PSID:ER2", "PSID:ER2", NEXT_WAVE)
