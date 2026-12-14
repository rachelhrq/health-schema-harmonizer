"""Connected components of the alignment graph: islands of comparable variables."""
from harmonizer.graph import SchemaAlignmentGraph
from harmonizer.islands import UnionFind, survey_islands
from harmonizer.models import AlignmentEdge, DerivationEdge, HealthConstruct, SurveyVariable


def con(cid):
    return HealthConstruct(cid, "d", "binary", cid)


def var(survey, code):
    return SurveyVariable(survey, code, code)


def link(g, v, c, w):
    g.add_edge(AlignmentEdge((v,), c, w, "", lambda row: None))


def test_islands_split_when_threshold_rises():
    g = SchemaAlignmentGraph()
    c = con("C")
    link(g, var("PSID", "A"), c, 0.5)
    link(g, var("BRFSS", "B"), c, 0.95)
    assert survey_islands(g, 0.0) == [frozenset({"PSID:A", "BRFSS:B"})]
    assert sorted(map(sorted, survey_islands(g, 0.9))) == [["BRFSS:B"], ["PSID:A"]]


def test_derivation_joins_two_islands():
    g = SchemaAlignmentGraph()
    a, b = con("Years"), con("Band")
    link(g, var("PSID", "AGE"), a, 0.9)
    link(g, var("BRFSS", "BAND"), b, 0.9)
    assert len(survey_islands(g)) == 2
    g.add_derivation(DerivationEdge(a, b, 1.0, "", lambda x: x))
    assert survey_islands(g) == [frozenset({"PSID:AGE", "BRFSS:BAND"})]


def test_variable_with_no_edges_is_its_own_island():
    g = SchemaAlignmentGraph()
    g.add_variable(var("MEPS", "LONELY"))
    assert survey_islands(g) == [frozenset({"MEPS:LONELY"})]


def test_union_find_path_compression_keeps_roots():
    uf = UnionFind()
    for a, b in [("a", "b"), ("b", "c"), ("c", "d"), ("x", "y")]:
        uf.union(a, b)
    assert uf.find("a") == uf.find("d") != uf.find("x")
    assert uf.find("x") == uf.find("y")
    assert uf.find("never-seen") == "never-seen"
