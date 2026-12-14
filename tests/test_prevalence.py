"""Harmonized prevalence over microdata, with the caveats each estimate carries."""
import pandas as pd
import pytest

from harmonizer.mappings import DEFAULT_MAPPINGS, build_graph
from harmonizer.prevalence import harmonize_column, prevalence


@pytest.fixture(scope="module")
def g():
    return build_graph(DEFAULT_MAPPINGS)


@pytest.fixture
def frames():
    brfss = pd.DataFrame({
        "DIABETE4": [1, 3, 7, 1, 2],
        "_LLCPWT": [10.0, 10.0, 10.0, 30.0, 10.0],
        "_AGEG5YR": [1, 7, 7, 13, 9],
        "SEXVAR": [1, 2, 1, 2, 1],
    })
    meps = pd.DataFrame({
        "DIABDX_M18": [1, 2, -1, 2, 2],
        "PERWT23F": [100.0, 100.0, 100.0, 200.0, 100.0],
        "AGE23X": [40, 50, 45, 70, 9],
        "SEX": [1, 2, 1, 2, 1],
    })
    return {"BRFSS": brfss, "MEPS": meps}


def test_harmonize_column_applies_the_edge_recode(g, frames):
    edge = next(e for e in g.edges_from_construct("DiabetesDiagnosis") if e.survey == "BRFSS")
    got = harmonize_column(frames["BRFSS"], edge)
    assert list(got) == [True, False, None, True, False]


def test_weighted_prevalence_uses_the_survey_weight(g, frames):
    res = {r.survey: r for r in prevalence(g, frames, "DiabetesDiagnosis")}
    # BRFSS: true weight 10+30=40, valid weight 10+10+30+10=60
    assert res["BRFSS"].weighted_estimate == pytest.approx(40 / 60)
    assert res["BRFSS"].unweighted_estimate == pytest.approx(2 / 4)


def test_missing_values_are_excluded_from_the_denominator(g, frames):
    res = {r.survey: r for r in prevalence(g, frames, "DiabetesDiagnosis")}
    assert res["BRFSS"].n == 4 and res["BRFSS"].n_missing == 1
    assert res["MEPS"].n == 4 and res["MEPS"].n_missing == 1


def test_proxy_edges_are_flagged_in_the_caveats(g):
    frames = {"PSID": pd.DataFrame({"ER84931": [1, 5, 1], "ER35265": [1.0, 1.0, 1.0],
                                    "ER35104": [40, 50, 60], "ER32000": [1, 2, 1]})}
    res = prevalence(g, frames, "HealthInsuranceStatus")[0]
    assert res.is_proxy
    assert any("family" in c.lower() for c in res.caveats)


def test_a_survey_without_the_construct_yields_no_estimate(g, frames):
    assert [r.survey for r in prevalence(g, frames, "OutOfPocketSpending")] == []


def test_age_filter_uses_each_surveys_own_age_variable(g, frames):
    res = {r.survey: r for r in prevalence(g, frames, "DiabetesDiagnosis", min_age=18)}
    assert res["MEPS"].n == 3        # the 9-year-old drops out
    assert res["BRFSS"].n == 4       # BRFSS is adults only already


def test_age_filter_maps_to_brfss_five_year_bands(g, frames):
    res = {r.survey: r for r in prevalence(g, frames, "DiabetesDiagnosis", min_age=65)}
    assert res["BRFSS"].n == 1       # only band 13 (80+) qualifies
    assert res["MEPS"].n == 1


def test_sex_filter_applies_across_differently_named_columns(g, frames):
    res = {r.survey: r for r in prevalence(g, frames, "DiabetesDiagnosis", sex=2)}
    assert res["BRFSS"].n == 2 and res["MEPS"].n == 2


def test_continuous_construct_reports_a_mean_not_a_rate(g):
    frames = {"MEPS": pd.DataFrame({"TOTSLF23": [0.0, 100.0, 200.0],
                                    "PERWT23F": [1.0, 1.0, 2.0],
                                    "AGE23X": [30, 40, 50], "SEX": [1, 2, 1]})}
    res = prevalence(g, frames, "OutOfPocketSpending")[0]
    assert res.statistic == "mean"
    assert res.weighted_estimate == pytest.approx((0 + 100 + 400) / 4)


def test_estimates_are_sorted_and_carry_their_variable(g, frames):
    out = prevalence(g, frames, "DiabetesDiagnosis")
    assert all(r.variable_uids for r in out)
    assert [r.survey for r in out] == sorted(r.survey for r in out)


# --- PSID analytic frame and age sentinels ----------------------------------
@pytest.fixture
def psid_frame():
    """PSID merges family health items onto every family member.

    ER35103 is relation to reference person: 10 = reference person, 20/22 = spouse,
    30 = child. Rows 1-3 are one family, so the reference person's diabetes value is
    repeated on the spouse and child rows. ER35104 999 is a missing age, not an age.
    """
    return {"PSID": pd.DataFrame({
        "ER35103": [10, 20, 30, 10, 10],
        "ER84587": [1, 1, 1, 5, 1],
        "ER35265": [100.0, 100.0, 100.0, 100.0, 100.0],
        "ER35104": [45, 44, 12, 60, 999],
        "ER32000": [1, 2, 1, 2, 1],
    })}


def test_psid_counts_each_family_once_not_once_per_member(g, psid_frame):
    """Counting the spouse and child rows would triple-count one reference person."""
    res = prevalence(g, psid_frame, "DiabetesDiagnosis")[0]
    assert res.n == 3, "only the three reference-person rows are analytic records"
    assert res.unweighted_estimate == pytest.approx(2 / 3)


def test_psid_missing_age_code_is_not_treated_as_an_age(g, psid_frame):
    """ER35104 = 999 means 'no age recorded'; it must not survive an age filter."""
    res = prevalence(g, psid_frame, "DiabetesDiagnosis", min_age=18)[0]
    assert res.n == 2, "the 999-age reference person must drop out, not count as 999 years old"


def test_negative_imputed_spending_is_missing_not_negative(g):
    """PSID ER85747 can be imputed below zero; spending has a non-negative domain."""
    frames = {"PSID": pd.DataFrame({"ER85747": [-270.98, 0.0, 500.0],
                                    "ER35103": [10, 10, 10],
                                    "ER35265": [1.0, 1.0, 1.0],
                                    "ER35104": [40, 50, 60], "ER32000": [1, 2, 1]})}
    res = prevalence(g, frames, "OutOfPocketSpending")[0]
    assert res.n == 2 and res.n_missing == 1
    assert res.weighted_estimate == pytest.approx(250.0)


def test_falls_back_to_a_weaker_edge_when_the_preferred_columns_are_absent(g):
    """An extract without the best variable should still produce an estimate, flagged lower."""
    frames = {"PSID": pd.DataFrame({"ER84943": [100.0, 300.0], "ER35103": [10, 10],
                                    "ER35265": [1.0, 1.0], "ER35104": [40, 50],
                                    "ER32000": [1, 2]})}
    res = prevalence(g, frames, "OutOfPocketSpending")[0]
    assert res.variable_uids == ("PSID:ER84943",)
    assert res.confidence == pytest.approx(0.75)


def test_nhis_diabetes_prevalence_is_plausible():
    """NHIS 2023 codebook: DIBEV_A yes 3,294 of 29,499 valid, about 11% unweighted."""
    from pathlib import Path

    import pandas as pd

    from harmonizer.mappings import build_graph
    from harmonizer.prevalence import prevalence

    path = Path(__file__).resolve().parents[1] / "data" / "derived" / "nhis_sample.csv.gz"
    if not path.exists():
        pytest.skip("NHIS extract not built")
    [r] = prevalence(build_graph(), {"NHIS": pd.read_csv(path)}, "DiabetesDiagnosis",
                     min_age=18)
    assert r.survey == "NHIS" and 0.08 <= r.weighted_estimate <= 0.14
