"""How many cross-survey answers need graph search rather than a plain dictionary lookup."""
from pathlib import Path

import pytest

from harmonizer.baseline import FlatConstructIndex
from harmonizer.graph import SchemaAlignmentGraph
from harmonizer.mappings import build_graph
from harmonizer.models import AlignmentEdge, DerivationEdge, HealthConstruct, SurveyVariable
from harmonizer.share import ShareResult, graph_only_share

V2_MAPPINGS = Path(__file__).parent / "golden" / "v2_schema_mappings.json"


def con(cid):
    return HealthConstruct(cid, "d", "binary", cid)


def var(survey, code):
    return SurveyVariable(survey, code, code)


def link(g, v, c, w=0.9):
    g.add_edge(AlignmentEdge((v,), c, w, "", lambda row: None))


def test_flat_lookup_matches_shared_construct():
    g = SchemaAlignmentGraph()
    c = con("Diabetes")
    link(g, var("PSID", "A"), c)
    link(g, var("BRFSS", "B"), c)
    link(g, var("BRFSS", "B2"), c)
    link(g, var("MEPS", "M"), con("Other"))
    idx = FlatConstructIndex.from_graph(g)
    assert idx.lookup("PSID:A", "BRFSS") == ["BRFSS:B", "BRFSS:B2"]
    assert idx.lookup("PSID:A", "MEPS") == []
    assert idx.lookup("PSID:A", "PSID") == []


def test_share_counts_derivation_pair_as_graph_only():
    g = SchemaAlignmentGraph()
    a, b = con("Years"), con("Band")
    link(g, var("PSID", "AGE"), a)
    link(g, var("BRFSS", "BAND"), b)
    g.add_derivation(DerivationEdge(a, b, 1.0, "", lambda x: x))
    r = graph_only_share(g)
    assert (r.total, r.graph_only) == (1, 1) and r.share == 1.0


def test_share_zero_when_every_pair_is_direct():
    g = SchemaAlignmentGraph()
    c = con("Diabetes")
    link(g, var("PSID", "A"), c)
    link(g, var("BRFSS", "B"), c)
    r = graph_only_share(g)
    assert r.total == 2 and r.graph_only == 0 and r.share == 0.0


def test_share_of_an_empty_graph_is_zero_not_an_error():
    r = graph_only_share(SchemaAlignmentGraph())
    assert (r.total, r.graph_only, r.share) == (0, 0, 0.0)


def test_v2_graph_share_is_four_of_seventy_two():
    r = graph_only_share(build_graph(V2_MAPPINGS))
    assert isinstance(r, ShareResult)
    assert (r.graph_only, r.total) == (4, 72)


def test_lineage_aware_flat_index_absorbs_pure_lineage_routes():
    """A flat dictionary keyed by wave can follow a successor link; the graph's edge over it
    is only what combines lineage with a bridge or a derivation."""
    from harmonizer.models import LineageEdge

    g = SchemaAlignmentGraph()
    c = con("Diabetes")
    old = SurveyVariable("PSID", "OLD", "old", wave=2021)
    new = var("PSID", "NEW")
    link(g, new, c)
    link(g, var("BRFSS", "B"), c)
    g.add_lineage(LineageEdge(old, new, 0.9, "", "test"))
    assert graph_only_share(g).graph_only == 1          # old -> B needs lineage
    assert graph_only_share(g, lineage_aware=True).graph_only == 0
