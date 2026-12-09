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
