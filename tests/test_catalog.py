"""Grouping and searching the source variables."""
from harmonizer.catalog import UNMAPPED, area_of, catalog_entries, search
from harmonizer.mappings import build_graph

GRAPH = build_graph()


def uids(entries):
    return [e.uid for e in entries]


def test_area_and_topic_come_from_the_construct():
    assert area_of(GRAPH, "BRFSS:DIABETE4") == ("Chronic conditions", "DiabetesDiagnosis")


def test_earlier_wave_inherits_its_successors_topic():
    assert area_of(GRAPH, "MEPS:DIABDX@2017") == ("Chronic conditions", "DiabetesDiagnosis")


def test_sex_and_weights_are_unmapped():
    assert area_of(GRAPH, "MEPS:SEX")[0] == UNMAPPED


def test_search_needs_every_word_and_ignores_case():
    hits = uids(search(catalog_entries(GRAPH), "DIABETES told"))
    assert "BRFSS:DIABETE4" in hits and "BRFSS:ASTHMA3" not in hits


def test_search_filters_by_area_and_survey():
    hits = search(catalog_entries(GRAPH), areas=["Access to care"], surveys=["NHIS"])
    assert set(uids(hits)) == {"NHIS:HICOV_A", "NHIS:MEDNG12M_A"}


def test_current_wave_only_unless_asked():
    assert all(e.wave == 2023 for e in catalog_entries(GRAPH))
    assert any(e.wave == 2017 for e in catalog_entries(GRAPH, earlier=True))


def test_sort_by_topic_keeps_areas_together_and_unmapped_last():
    areas = [e.area for e in search(catalog_entries(GRAPH))]
    runs = [a for i, a in enumerate(areas) if i == 0 or areas[i - 1] != a]
    assert len(runs) == len(set(runs)) and runs[-1] == UNMAPPED


def test_sort_by_survey():
    surveys = [e.survey for e in search(catalog_entries(GRAPH), sort="Survey")]
    assert surveys == sorted(surveys)
