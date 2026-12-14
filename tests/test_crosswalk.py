"""Crosswalk search: best-first (Dijkstra) maximisation of multiplicative path confidence."""
import itertools
import random

import pytest

from harmonizer.crosswalk import diagnose, find_crosswalk
from harmonizer.graph import SchemaAlignmentGraph
from harmonizer.models import (
    AlignmentEdge,
    HealthConstruct,
    SurveyVariable,
    UnknownNodeError,
)


def con(cid):
    return HealthConstruct(cid, "d", "binary", cid)


def v(survey, code):
    return SurveyVariable(survey, code, f"{code} label")


def link(g, variable, construct, w, kind="exact"):
    g.add_edge(AlignmentEdge((variable,), construct, w, "", lambda row: None, kind))


@pytest.fixture
def g():
    """PSID has no cost-barrier question; BRFSS MEDCOST1 bridges insurance to cost barrier."""
    g = SchemaAlignmentGraph()
    ins, cost, diab = con("HealthInsuranceStatus"), con("CostBarrierToCare"), con("DiabetesDiagnosis")
    link(g, v("PSID", "ER84931"), ins, 0.70)
    link(g, v("BRFSS", "_HLTHPL1"), ins, 0.95)
    link(g, v("MEPS", "INSCOV23"), ins, 0.90)
    link(g, v("BRFSS", "MEDCOST1"), cost, 0.95)
    link(g, v("BRFSS", "MEDCOST1"), ins, 0.35, "proxy")
    link(g, v("MEPS", "AFRDCA42"), cost, 0.90)
    link(g, v("PSID", "ER84587"), diab, 0.95)
    link(g, v("BRFSS", "DIABETE4"), diab, 0.95)
    return g


def test_direct_two_hop_crosswalk(g):
    best = find_crosswalk(g, "PSID:ER84587", "BRFSS")[0]
    assert best.target.uid == "BRFSS:DIABETE4"
    assert best.hops == 2
    assert best.confidence == pytest.approx(0.95 * 0.95)


def test_multi_hop_proxy_found_when_no_direct_path(g):
    """PSID cannot reach CostBarrierToCare in two hops; the graph routes through MEDCOST1."""
    paths = find_crosswalk(g, "PSID:ER84931", "MEPS", max_hops=4)
    by_target = {p.target.uid: p for p in paths}
    assert "MEPS:AFRDCA42" in by_target
    hop = by_target["MEPS:AFRDCA42"]
    assert hop.hops == 4
    assert hop.node_uids == ("PSID:ER84931", "HealthInsuranceStatus", "BRFSS:MEDCOST1",
                             "CostBarrierToCare", "MEPS:AFRDCA42")
    assert hop.confidence == pytest.approx(0.70 * 0.35 * 0.95 * 0.90)
    assert hop.is_proxy


def test_paths_ranked_by_confidence_descending(g):
    scores = [p.confidence for p in find_crosswalk(g, "PSID:ER84931", "BRFSS", max_hops=4)]
    assert scores == sorted(scores, reverse=True)


def test_source_is_never_its_own_target(g):
    assert all(p.target.uid != "PSID:ER84931"
               for p in find_crosswalk(g, "PSID:ER84931", "PSID", max_hops=4))


def test_max_hops_limits_search(g):
    assert find_crosswalk(g, "PSID:ER84931", "MEPS", max_hops=2)[0].target.uid == "MEPS:INSCOV23"
    assert all(p.hops <= 2 for p in find_crosswalk(g, "PSID:ER84931", "MEPS", max_hops=2))


def test_threshold_above_every_edge_returns_empty_without_crashing(g):
    assert find_crosswalk(g, "PSID:ER84931", "BRFSS", min_confidence=0.99) == []


def test_min_confidence_drops_the_proxy_bridge(g):
    targets = {p.target.uid for p in find_crosswalk(g, "PSID:ER84931", "MEPS",
                                                    min_confidence=0.5, max_hops=4)}
    assert "MEPS:AFRDCA42" not in targets
    assert "MEPS:INSCOV23" in targets


def test_unknown_source_raises_named_error(g):
    with pytest.raises(UnknownNodeError, match="PSID:NOPE"):
        find_crosswalk(g, "PSID:NOPE", "BRFSS")


def test_unknown_target_survey_rejected(g):
    with pytest.raises(ValueError, match="NHANES"):
        find_crosswalk(g, "PSID:ER84931", "NHANES")


def test_no_path_reports_a_reason(g):
    g2 = SchemaAlignmentGraph()
    link(g2, v("PSID", "ER84931"), con("HealthInsuranceStatus"), 0.7)
    link(g2, v("MEPS", "TOTSLF23"), con("OutOfPocketSpending"), 0.9)
    assert find_crosswalk(g2, "PSID:ER84931", "MEPS", max_hops=4) == []
    assert "no path" in diagnose(g2, "PSID:ER84931", "MEPS").lower()


# ---------------------------------------------------------------------------
# Falsification clause 1: the returned path is never beaten by another valid path.
# ---------------------------------------------------------------------------
def _random_graph(rng):
    g = SchemaAlignmentGraph()
    constructs = [con(f"C{i}") for i in range(rng.randint(2, 5))]
    variables = [v(rng.choice(["PSID", "BRFSS", "MEPS"]), f"X{i}")
                 for i in range(rng.randint(4, 9))]
    for var in variables:
        for c in rng.sample(constructs, rng.randint(1, len(constructs))):
            link(g, var, c, round(rng.uniform(0.05, 1.0), 3))
    return g, variables


def _exhaustive_best(g, source_uid, target_survey, max_hops):
    """Enumerate every simple alternating path by brute force; return best product per target."""
    best: dict[str, float] = {}

    def walk(uid, visited, product, hops):
        if hops > max_hops:
            return
        if hops and hops % 2 == 0 and g.is_variable(uid) and uid != source_uid:
            node = g[uid]
            if node.survey == target_survey:
                best[uid] = max(best.get(uid, 0.0), product)
        if hops == max_hops:
            return
        edges = (g.edges_from_variable(uid) if g.is_variable(uid)
                 else g.edges_from_construct(uid))
        for e in edges:
            nxt = (e.construct.construct_id if g.is_variable(uid)
                   else e.source_vars[0].uid)
            if nxt in visited:
                continue
            walk(nxt, visited | {nxt}, product * e.confidence, hops + 1)

    walk(source_uid, {source_uid}, 1.0, 0)
    return best


@pytest.mark.parametrize("seed", range(50))
def test_dijkstra_matches_exhaustive_enumeration(seed):
    rng = random.Random(seed)
    g, variables = _random_graph(rng)
    for source in variables:
        for survey in ("PSID", "BRFSS", "MEPS"):
            got = {p.target.uid: p.confidence
                   for p in find_crosswalk(g, source.uid, survey, max_hops=4)}
            want = _exhaustive_best(g, source.uid, survey, max_hops=4)
            assert set(got) == set(want), f"seed {seed} {source.uid}->{survey}"
            for uid, conf in want.items():
                assert got[uid] == pytest.approx(conf), (
                    f"seed {seed}: {source.uid}->{uid} returned {got[uid]} "
                    f"but a better path with {conf} exists")


def test_a_deliberately_broken_search_is_caught():
    """A first-match search (no optimality) must fail the falsification assertion."""
    g = SchemaAlignmentGraph()
    c = con("C")
    link(g, v("PSID", "A"), c, 0.9)
    link(g, v("BRFSS", "LOW"), c, 0.1)
    link(g, v("BRFSS", "HIGH"), c, 0.99)
    best = find_crosswalk(g, "PSID:A", "BRFSS")[0]
    assert best.target.code == "HIGH"
    assert best.confidence > 0.9 * 0.1
