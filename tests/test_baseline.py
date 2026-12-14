"""The straightforward alternative, and where it breaks.

The spec's alternative is a set of hand-authored pairwise mapping dictionaries, one per
ordered survey pair. These tests pin down the two claims the SPEC makes about it: it cannot
resolve a target the author never wrote down, and its rule count grows with S(S-1).
"""
import pytest

from harmonizer.baseline import PairwiseMappingTable, rule_counts
from harmonizer.crosswalk import find_crosswalk
from harmonizer.mappings import DEFAULT_MAPPINGS, build_graph


@pytest.fixture(scope="module")
def g():
    return build_graph(DEFAULT_MAPPINGS)


@pytest.fixture(scope="module")
def table(g):
    return PairwiseMappingTable.from_graph(g)


def test_baseline_resolves_an_ordinary_direct_pair(table):
    got = dict(table.lookup("PSID:ER84587", "BRFSS"))
    assert "BRFSS:DIABETE4" in got


def test_baseline_fails_the_psid_cost_barrier_case(table, g):
    """PSID has no cost-barrier item, so no pairwise rule was ever authored for it."""
    assert table.lookup("PSID:ER84931", "MEPS", construct="CostBarrierToCare") == []
    routed = [p for p in find_crosswalk(g, "PSID:ER84931", "MEPS", max_hops=4)
              if p.target.uid == "MEPS:AFRDCA42"]
    assert routed, "the graph should still reach AFRDCA42 through the MEDCOST1 bridge"
    assert routed[0].hops == 4


def test_baseline_misses_what_the_graph_finds(table, g):
    """Across the whole catalogue the graph strictly dominates the pairwise table."""
    graph_only = []
    for uid in g.variables:
        for survey in g.surveys():
            if g[uid].survey == survey:
                continue
            got = {t for t, _ in table.lookup(uid, survey)}
            want = {p.target.uid for p in find_crosswalk(g, uid, survey, max_hops=4)}
            graph_only.extend((uid, survey, t) for t in want - got)
            assert not (got - want), f"baseline invented {got - want} for {uid}->{survey}"
    assert graph_only, "the graph must find pairs the pairwise table cannot"


def test_rule_counts_grow_quadratically_in_surveys():
    counts = rule_counts(surveys=(3, 4, 5, 10), variables_per_survey=12)
    assert counts[3]["pairwise_tables"] == 6
    assert counts[10]["pairwise_tables"] == 90
    assert counts[10]["graph_edges"] == 120
    ratios = [counts[s]["pairwise_rules"] / counts[s]["graph_edges"] for s in (3, 4, 5, 10)]
    assert ratios == sorted(ratios), "pairwise cost must grow faster than graph cost"
