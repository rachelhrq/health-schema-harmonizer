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
from harmonizer.crosswalk import find_all
from harmonizer.mappings import build_graph
from harmonizer.models import WAVES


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


# ---------------------------------------------------------------------------
# Derivation (directed construct -> construct) and lineage (variable@wave -> successor)
# ---------------------------------------------------------------------------
from harmonizer.models import BASE_WAVE, DerivationEdge, LineageEdge  # noqa: E402


def vw(survey, code, wave):
    return SurveyVariable(survey, code, f"{code} label", wave=wave)


def derive(g, src, dst, w):
    g.add_derivation(DerivationEdge(src, dst, w, "", lambda x: x))


def succ(g, old, new, w, reversible=False):
    g.add_lineage(LineageEdge(old, new, w, "", "test", reversible))


@pytest.fixture
def age_graph():
    g = SchemaAlignmentGraph()
    years, band = con("AgeYears"), con("AgeBand5")
    link(g, v("PSID", "AGE"), years, 0.95)
    link(g, v("BRFSS", "BAND"), band, 0.95)
    derive(g, years, band, 1.0)
    return g


def test_derivation_reaches_target_with_no_shared_construct(age_graph):
    paths = find_crosswalk(age_graph, "PSID:AGE", "BRFSS")
    assert [p.target.uid for p in paths] == ["BRFSS:BAND"]
    p = paths[0]
    assert p.derivation_steps == 1 and p.lineage_steps == 0
    assert p.hops == 3 and not p.is_direct
    assert p.node_uids == ("PSID:AGE", "AgeYears", "AgeBand5", "BRFSS:BAND")
    assert p.confidence == pytest.approx(0.95 * 1.0 * 0.95)


def test_derivation_is_not_traversed_backward(age_graph):
    assert find_crosswalk(age_graph, "BRFSS:BAND", "PSID") == []


def test_lineage_chain_confidence_is_product():
    g = SchemaAlignmentGraph()
    a17, a19, a23 = vw("BRFSS", "A", 2017), vw("BRFSS", "A", 2019), vw("BRFSS", "A", 2023)
    succ(g, a17, a19, 0.9)
    succ(g, a19, a23, 0.8)
    p = find_crosswalk(g, a17.uid, "BRFSS")[0]
    assert p.target.uid == "BRFSS:A" and p.lineage_steps == 2 and p.hops == 0
    assert p.confidence == pytest.approx(0.72)


def test_irreversible_lineage_not_traversed_backward():
    g = SchemaAlignmentGraph()
    old, new = vw("BRFSS", "A", 2017), vw("BRFSS", "A", 2023)
    succ(g, old, new, 0.9, reversible=False)
    assert find_crosswalk(g, new.uid, "BRFSS", target_wave=2017) == []


def test_reversible_lineage_reaches_earlier_wave():
    g = SchemaAlignmentGraph()
    old, new = vw("BRFSS", "A", 2017), vw("BRFSS", "A", 2023)
    succ(g, old, new, 0.9, reversible=True)
    p = find_crosswalk(g, new.uid, "BRFSS", target_wave=2017)[0]
    assert p.target.uid == "BRFSS:A@2017" and p.lineage_steps == 1


def test_source_in_earlier_wave_routes_via_lineage_to_2023_then_across():
    g = SchemaAlignmentGraph()
    c = con("Diabetes")
    old, new = vw("PSID", "ER68459", 2017), vw("PSID", "ER84587", 2023)
    succ(g, old, new, 0.9)
    link(g, new, c, 0.95)
    link(g, v("BRFSS", "DIABETE4"), c, 0.95)
    p = find_crosswalk(g, old.uid, "BRFSS")[0]
    assert p.target.uid == "BRFSS:DIABETE4"
    assert p.lineage_steps == 1 and p.hops == 2
    assert p.confidence == pytest.approx(0.9 * 0.95 * 0.95)


def test_max_lineage_limits_the_chain():
    g = SchemaAlignmentGraph()
    a = [vw("BRFSS", "A", w) for w in (2017, 2019, 2021, 2023)]
    for x, y in zip(a, a[1:]):
        succ(g, x, y, 0.9)
    assert find_crosswalk(g, a[0].uid, "BRFSS", max_lineage=2) == []
    assert len(find_crosswalk(g, a[0].uid, "BRFSS", max_lineage=3)) == 1


def test_derivation_cycle_terminates():
    g = SchemaAlignmentGraph()
    a, b = con("A"), con("B")
    link(g, v("PSID", "X"), a, 0.9)
    link(g, v("BRFSS", "Y"), b, 0.9)
    derive(g, a, b, 0.9)
    derive(g, b, a, 0.9)
    assert [p.target.uid for p in find_crosswalk(g, "PSID:X", "BRFSS")] == ["BRFSS:Y"]


def test_lineage_diamond_returns_each_target_once():
    g = SchemaAlignmentGraph()
    s, m1, m2, t = (vw("BRFSS", c, w) for c, w in
                    (("S", 2017), ("M1", 2019), ("M2", 2019), ("T", 2021)))
    succ(g, s, m1, 0.9)
    succ(g, s, m2, 0.5)
    succ(g, m1, t, 0.9)
    succ(g, m2, t, 0.9)
    paths = find_crosswalk(g, s.uid, "BRFSS", target_wave=2021)
    assert [p.target.uid for p in paths] == ["BRFSS:T@2021"]
    assert paths[0].confidence == pytest.approx(0.81)


def test_unreachable_with_derivation_and_lineage_present_returns_empty_and_diagnoses(age_graph):
    assert find_crosswalk(age_graph, "BRFSS:BAND", "MEPS") == []
    assert "no path" in diagnose(age_graph, "BRFSS:BAND", "MEPS").lower()


def _random_extended_graph(rng):
    g = SchemaAlignmentGraph()
    constructs = [con(f"C{i}") for i in range(rng.randint(2, 4))]
    bases = [v(rng.choice(["PSID", "BRFSS", "MEPS"]), f"X{i}") for i in range(rng.randint(3, 6))]
    sources = list(bases)
    for var in bases:
        for c in rng.sample(constructs, rng.randint(1, len(constructs))):
            link(g, var, c, round(rng.uniform(0.05, 1.0), 3))
        prev = var
        for wave in (2021, 2019):
            if rng.random() < 0.6:
                old = vw(var.survey, var.code, wave)
                succ(g, old, prev, round(rng.uniform(0.3, 1.0), 3), rng.random() < 0.5)
                sources.append(old)
                prev = old
    for _ in range(rng.randint(0, 3)):
        a, b = rng.sample(constructs, 2)
        derive(g, a, b, round(rng.uniform(0.3, 1.0), 3))
    return g, sources


def _exhaustive_extended(g, source_uid, target_survey, target_wave, max_hops, max_lineage):
    """Brute-force every simple path over alignment, derivation and lineage edges."""
    best: dict[str, float] = {}

    def walk(uid, visited, product, hops, lin):
        if (uid != source_uid and g.is_variable(uid) and g[uid].survey == target_survey
                and g[uid].wave == target_wave):
            best[uid] = max(best.get(uid, 0.0), product)
        moves = []
        if g.is_variable(uid):
            moves += [(e.construct.construct_id, e.confidence, 1, 0)
                      for e in g.edges_from_variable(uid)]
            moves += [(e.target.uid, e.confidence, 0, 1) for e in g.lineage_from(uid)]
            moves += [(e.source.uid, e.confidence, 0, 1) for e in g.lineage_to(uid)
                      if e.reversible]
        else:
            moves += [(e.source_vars[0].uid, e.confidence, 1, 0)
                      for e in g.edges_from_construct(uid)]
            moves += [(e.target.construct_id, e.confidence, 1, 0)
                      for e in g.derivations_from(uid)]
        for nxt, w, dh, dl in moves:
            if nxt in visited or hops + dh > max_hops or lin + dl > max_lineage:
                continue
            walk(nxt, visited | {nxt}, product * w, hops + dh, lin + dl)

    walk(source_uid, {source_uid}, 1.0, 0, 0)
    return best


@pytest.mark.parametrize("seed", range(50))
def test_dijkstra_matches_exhaustive_enumeration_with_derivations_and_lineage(seed):
    rng = random.Random(1000 + seed)
    g, sources = _random_extended_graph(rng)
    for source in sources:
        for survey in ("PSID", "BRFSS", "MEPS"):
            for wave in (BASE_WAVE, 2021):
                got = {p.target.uid: p.confidence for p in find_crosswalk(
                    g, source.uid, survey, max_hops=4, target_wave=wave, max_lineage=2)}
                want = _exhaustive_extended(g, source.uid, survey, wave, 4, 2)
                assert set(got) == set(want), f"seed {seed} {source.uid}->{survey}@{wave}"
                for uid, conf in want.items():
                    assert got[uid] == pytest.approx(conf), (
                        f"seed {seed}: {source.uid}->{uid}: got {got[uid]}, best is {conf}")


def test_tie_prefers_the_route_with_fewer_hops_and_never_revisits_a_node():
    """A zero-cost cycle through the source gives an equal-cost 4-hop state; the 2-hop wins."""
    g = SchemaAlignmentGraph()
    c1, c2, c3 = con("C1"), con("C2"), con("C3")
    s, t, w = v("PSID", "S"), v("BRFSS", "T"), v("MEPS", "V")
    link(g, s, c1, 1.0)
    link(g, s, c2, 0.5)
    link(g, t, c2, 1.0)
    link(g, w, c1, 1.0)
    link(g, w, c3, 1.0)
    link(g, t, c3, 0.3)
    [path] = find_crosswalk(g, "PSID:S", "BRFSS")
    assert len(set(path.node_uids)) == len(path.node_uids)
    assert path.is_direct and path.hops == 2


def test_diagnose_names_the_hop_limit_when_that_is_the_cause(g):
    msg = diagnose(g, "PSID:ER84931", "MEPS", max_hops=1)
    assert "hop" in msg and "blind spot" not in msg and "threshold" not in msg


def test_diagnose_names_the_wave_when_that_is_the_cause(g):
    msg = diagnose(g, "PSID:ER84931", "BRFSS", target_wave=2017)
    assert "2017" in msg and "threshold" not in msg


def test_diagnose_hop_limit_not_called_a_blind_spot():
    g = SchemaAlignmentGraph()
    years, band = con("AgeYears"), con("AgeBand5")
    link(g, v("PSID", "AGE"), years, 0.95)
    link(g, v("BRFSS", "BAND"), band, 0.95)
    derive(g, years, band, 1.0)
    msg = diagnose(g, "PSID:AGE", "BRFSS", max_hops=2)
    assert "blind spot" not in msg and "hop" in msg


def test_unknown_target_wave_is_rejected(g):
    with pytest.raises(ValueError):
        find_crosswalk(g, "PSID:ER84931", "BRFSS", target_wave=2018)


def test_a_lossy_lineage_edge_cannot_be_marked_reversible():
    from harmonizer.models import SchemaValidationError
    old, new = vw("MEPS", "X", 2017), vw("MEPS", "X", 2019)
    with pytest.raises(SchemaValidationError):
        LineageEdge(old, new, 0.7, "", "t", reversible=True, kind="redesign")
    LineageEdge(old, new, 0.9, "", "t", reversible=True, kind="rename")


def test_find_all_covers_every_survey_including_related_items_in_the_source_one():
    graph = build_graph()
    paths = find_all(graph, "PSID:ER85747")
    targets = {p.target.uid for p in paths}
    assert {"PSID:ER84943", "MEPS:TOTSLF23"} <= targets
    assert "PSID:ER85747" not in targets
    assert [p.confidence for p in paths] == sorted((p.confidence for p in paths), reverse=True)


def test_find_all_matches_per_survey_search():
    graph = build_graph()
    by_survey = {p.target.uid for s in graph.surveys()
                 for p in find_crosswalk(graph, "PSID:ER84931", s)}
    assert {p.target.uid for p in find_all(graph, "PSID:ER84931")} == by_survey


def test_find_all_can_include_earlier_waves():
    graph = build_graph()
    assert {p.target.wave for p in find_all(graph, "BRFSS:DIABETE4")} == {2023}
    assert 2017 in {p.target.wave for p in find_all(graph, "BRFSS:DIABETE4", waves=WAVES)}
