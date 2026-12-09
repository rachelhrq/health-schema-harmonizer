"""Tests for PSID cross-year index and label-file parsing."""
import pandas as pd
import pytest

from crosswave.ingest_psid import clean_text, parse_crosswalk, parse_label_file

DO_TEXT = '''
label variable  ER30003      "RELATIONSHIP TO HEAD                  68" ;
label variable  ER30022      "RELATIONSHIP TO HEAD                  69" ;
label variable  ER34703      "RELATION TO REFERENCE PERSON          19" ;
'''


@pytest.fixture
def mini_do(tmp_path):
    p = tmp_path / "mini.do"
    p.write_text(DO_TEXT)
    return p


@pytest.fixture
def mini_xyr(tmp_path):
    cols = ["TYPE", "CATEGORY", "TEXT", "HEAD_WIFE", "VAR_COUNT",
            "Y1968", "Y1969", "Y1970", "Y2019"]
    rows = [
        ["INDIVIDUAL", "SURVEY INFORMATION",
         "01>SURVEY INFORMATION\n02>Interview Information\n03>relationship to head/reference person:",
         None, 3, "ER30003", "ER30022", None, "ER34703"],
        ["FAMILY PUBLIC", "INCOME", "01>INCOME\n02>Total family income:",
         None, 2, "V81", None, "V1514", None],
        ["FAMILY RESTRICTED", "GEOGRAPHY", "01>GEOGRAPHY\n02>Census tract:",
         None, 1, "V999", None, None, None],
    ]
    p = tmp_path / "mini_xyr.xlsx"
    pd.DataFrame(rows, columns=cols).to_excel(p, index=False)
    return p


def test_parse_label_file(mini_do):
    labels = parse_label_file(mini_do)
    assert labels["ER30003"] == "RELATIONSHIP TO HEAD 68"
    assert labels["ER34703"] == "RELATION TO REFERENCE PERSON 19"


def test_clean_text_flattens_hierarchy():
    assert clean_text("01>INCOME\n02>Total family income:") == "INCOME / Total family income"


def test_lineage_row_order(mini_xyr, mini_do):
    series = parse_crosswalk(mini_xyr, parse_label_file(mini_do))
    for s in series:
        years = [w["year"] for w in s["waves"]]
        assert years == sorted(years) and len(set(years)) == len(years)


def test_lineage_row_with_gaps(mini_xyr, mini_do):
    series = {s["series_id"]: s for s in parse_crosswalk(mini_xyr, parse_label_file(mini_do))}
    inc = series["V81"]
    assert [(w["year"], w["name"]) for w in inc["waves"]] == [(1968, "V81"), (1970, "V1514")]


def test_per_wave_labels_attached(mini_xyr, mini_do):
    series = {s["series_id"]: s for s in parse_crosswalk(mini_xyr, parse_label_file(mini_do))}
    waves = {w["year"]: w for w in series["ER30003"]["waves"]}
    assert "HEAD" in waves[1968]["label"]
    assert "REFERENCE PERSON" in waves[2019]["label"]
    # family vars have no per-wave label file: fall back to the series text
    fam = series["V81"]["waves"][0]
    assert fam["label"] == "INCOME / Total family income"


def test_restricted_rows_excluded(mini_xyr, mini_do):
    ids = {s["series_id"] for s in parse_crosswalk(mini_xyr, parse_label_file(mini_do))}
    assert "V999" not in ids
