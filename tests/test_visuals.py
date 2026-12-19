"""The confidence bands and route diagrams."""
from harmonizer.confidence import BANDS, band_for, links_kept
from harmonizer.crosswalk import find_crosswalk
from harmonizer.diagram import route_dot
from harmonizer.mappings import build_graph

GRAPH = build_graph()


def test_bands_cover_zero_to_one_without_gaps():
    ordered = sorted(BANDS, key=lambda b: b.low)
    assert ordered[0].low == 0.0 and ordered[-1].high == 1.0
    assert all(a.high == b.low for a, b in zip(ordered, ordered[1:]))


def test_band_boundaries_belong_to_the_upper_band():
    assert band_for(0.95).name == "Same measure"
    assert band_for(0.80).name == "Close match"
    assert band_for(0.79).name == "Caution"
    assert band_for(0.35).name == "Weak stand-in"
    assert band_for(1.0).name == "Same measure"


def test_links_kept_shrinks_as_threshold_rises():
    kept, total = links_kept(GRAPH, 0.0)
    assert kept == total
    assert links_kept(GRAPH, 0.9)[0] < total


def test_diagram_draws_every_step_once():
    paths = find_crosswalk(GRAPH, "PSID:ER84931", "MEPS")
    dot = route_dot(paths + paths)
    for path in paths:
        for a, b in zip(path.node_uids, path.node_uids[1:]):
            assert dot.count(f'"{a}" -> "{b}"') == 1
    assert dot.startswith("digraph")


def test_diagram_labels_edges_with_confidence():
    path = find_crosswalk(GRAPH, "BRFSS:DIABETE4", "MEPS")[0]
    assert f'label="{path.edges[0].confidence:.2f}"' in route_dot([path])
