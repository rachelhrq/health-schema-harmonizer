"""Tests for GSS metadata extraction from a Stata cumulative file."""
import numpy as np
import pandas as pd
import pytest

from crosswave.ingest_gss import extract_gss_metadata


@pytest.fixture
def mini_dta(tmp_path):
    df = pd.DataFrame({
        "year": [1972, 1972, 1990, 2016],
        "educ": [12.0, np.nan, np.nan, 16.0],
        "sex": [1.0, 2.0, 1.0, 2.0],
        "neverasked": [np.nan] * 4,
    })
    path = tmp_path / "mini.dta"
    df.to_stata(
        path,
        write_index=False,
        variable_labels={
            "year": "gss year for this respondent",
            "educ": "highest year of school completed",
            "sex": "respondents sex",
            "neverasked": "placeholder never fielded",
        },
    )
    return path


def by_name(rows):
    return {r["name"]: r for r in rows}


def test_years_from_nonmissing(mini_dta):
    rows = by_name(extract_gss_metadata(mini_dta, chunksize=2))
    assert rows["educ"]["years"] == [1972, 2016]
    assert rows["sex"]["years"] == [1972, 1990, 2016]


def test_label_and_value_labels_carried(mini_dta):
    rows = by_name(extract_gss_metadata(mini_dta))
    assert rows["educ"]["label"] == "highest year of school completed"
    assert isinstance(rows["educ"]["value_labels"], dict)


def test_never_asked_variable_dropped(mini_dta):
    rows = by_name(extract_gss_metadata(mini_dta))
    assert "neverasked" not in rows


@pytest.fixture
def coded_missing_dta(tmp_path):
    """ICPSR-style file: 'not asked' stored as a labeled code (0=IAP), not as NaN."""
    df = pd.DataFrame({
        "YEAR": [1972, 1990, 2016, 2016],
        "INCOME16": [0, 0, 5, 98],      # only a real answer in 2016
        "SPKATH": [1, 9, 0, 2],         # real answers in 1972 and 2016; 9=NA in 1990
    }).astype("int32")
    path = tmp_path / "coded.dta"
    labels = {0: "IAP", 98: "DK", 99: "NA", 5: "$5000 TO 5999"}
    df.to_stata(path, write_index=False,
                variable_labels={"YEAR": "gss year", "INCOME16": "total family income",
                                 "SPKATH": "allow anti-religionist to speak"},
                value_labels={"INCOME16": labels, "SPKATH": {0: "IAP", 1: "YES", 2: "NO", 8: "DK", 9: "NA"}})
    return path


def test_labeled_missing_codes_do_not_count_as_asked(coded_missing_dta):
    rows = by_name(extract_gss_metadata(coded_missing_dta))
    assert rows["income16"]["years"] == [2016]
    assert rows["spkath"]["years"] == [1972, 2016]
