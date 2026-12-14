"""Export: a harmonized CSV and a runnable pandas snippet."""
import pandas as pd
import pytest

from harmonizer.crosswalk import find_crosswalk
from harmonizer.export import harmonized_frame, pandas_snippet
from harmonizer.mappings import DEFAULT_MAPPINGS, build_graph


@pytest.fixture(scope="module")
def g():
    return build_graph(DEFAULT_MAPPINGS)


@pytest.fixture
def frames():
    return {"BRFSS": pd.DataFrame({"DIABETE4": [1, 3, 7], "_LLCPWT": [1.0, 2.0, 1.0]}),
            "MEPS": pd.DataFrame({"DIABDX_M18": [1, 2, -1], "PERWT23F": [1.0, 1.0, 1.0]})}


def test_harmonized_frame_has_one_row_per_respondent_per_survey(g, frames):
    df = harmonized_frame(g, frames, "DiabetesDiagnosis")
    assert len(df) == 6
    assert set(df.columns) == {"survey", "source_variables", "raw", "harmonized", "weight"}
    assert set(df.survey) == {"BRFSS", "MEPS"}


def test_harmonized_frame_keeps_the_raw_code_beside_the_recoded_value(g, frames):
    df = harmonized_frame(g, frames, "DiabetesDiagnosis")
    row = df[(df.survey == "BRFSS") & (df.raw == "DIABETE4=7")].iloc[0]
    assert row.harmonized is None


def test_snippet_compiles_and_mentions_the_real_codes(g):
    path = find_crosswalk(g, "PSID:ER84587", "BRFSS")[0]
    code = pandas_snippet(path)
    compile(code, "<snippet>", "exec")
    assert "ER84587" in code and "DIABETE4" in code


def test_snippet_for_a_proxy_path_warns_in_a_comment(g):
    path = next(p for p in find_crosswalk(g, "PSID:ER84931", "MEPS", max_hops=4)
                if p.target.uid == "MEPS:AFRDCA42")
    code = pandas_snippet(path)
    compile(code, "<snippet>", "exec")
    assert "proxy" in code.lower()


def test_snippet_for_a_derivation_route_names_the_derivation():
    from harmonizer.crosswalk import find_crosswalk
    from harmonizer.export import pandas_snippet
    from harmonizer.mappings import build_graph
    g = build_graph()
    [path] = find_crosswalk(g, "PSID:ER35104", "BRFSS")
    text = pandas_snippet(path)
    assert "AgeYears" in text and "AgeBand5" in text
    compile(text, "snippet", "exec")
