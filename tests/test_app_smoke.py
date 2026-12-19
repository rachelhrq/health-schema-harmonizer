"""The Streamlit app must import, run and render all three modes without raising."""
from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"


@pytest.fixture(scope="module")
def app():
    at = st_testing.AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    return at


def test_app_runs_without_exception(app):
    assert not app.exception


def test_all_three_interaction_modes_render(app):
    labels = {t.label for t in app.tabs}
    assert {"Crosswalk Finder", "Coverage & Blind Spots", "Prevalence Explorer"} <= labels


def test_crosswalk_tab_shows_a_route(app):
    assert any("→" in c.value for c in app.code)


def test_blind_spots_are_surfaced(app):
    assert any("CostBarrierToCare" in e.value for e in app.error)


def test_new_tabs_render(app):
    labels = {t.label for t in app.tabs}
    assert {"Series Over Time", "Survey Islands"} <= labels


def test_series_tab_lists_waves_and_flags_breaks():
    at = st_testing.AppTest.from_file(str(APP), default_timeout=120).run()
    at.selectbox(key="series_construct").select("DiabetesDiagnosis")
    at.selectbox(key="series_survey").select("MEPS").run()
    assert not at.exception
    text = " ".join(df.value.to_string() for df in at.dataframe)
    assert "2017" in text and "2023" in text and "break" in text


def test_crosswalk_shows_a_derivation_route():
    at = st_testing.AppTest.from_file(str(APP), default_timeout=120).run()
    at.selectbox(key="source").select("PSID:ER35104").run()
    assert not at.exception
    assert any("AgeBand5" in c.value and "→" in c.value for c in at.code)
    assert any("Derivation" in c.value for c in list(at.caption) + list(at.info))


def test_app_without_nhis_extract_warns_and_still_runs(monkeypatch):
    real = Path.exists
    monkeypatch.setattr(Path, "exists",
                        lambda self: False if "nhis_sample" in str(self) else real(self))
    import streamlit as st
    st.cache_data.clear()
    at = st_testing.AppTest.from_file(str(APP), default_timeout=120).run()
    assert not at.exception
    assert any("NHIS" in w.value for w in at.sidebar.warning)
    st.cache_data.clear()


def test_app_without_psid_extract_still_runs(monkeypatch):
    real = Path.exists
    monkeypatch.setattr(Path, "exists",
                        lambda self: False if "psid_sample" in str(self) else real(self))
    import streamlit as st
    st.cache_data.clear()
    at = st_testing.AppTest.from_file(str(APP), default_timeout=120).run()
    assert not at.exception
    assert any("PSID" in w.value for w in at.sidebar.warning)
    st.cache_data.clear()


def test_search_narrows_the_source_variables():
    at = st_testing.AppTest.from_file(str(APP), default_timeout=120).run()
    everything = len(at.selectbox(key="source").options)
    at.text_input(key="search").input("asthma").run()
    assert not at.exception
    assert 0 < len(at.selectbox(key="source").options) < everything


def test_search_with_no_match_leaves_other_tabs_working():
    at = st_testing.AppTest.from_file(str(APP), default_timeout=120).run()
    at.text_input(key="search").input("zzzz").run()
    assert not at.exception
    assert any("No variable matches" in i.value for i in at.info)
    assert at.selectbox(key="series_construct")


def test_confidence_ruler_explains_the_bands():
    at = st_testing.AppTest.from_file(str(APP), default_timeout=120).run()
    text = " ".join(m.value for m in at.markdown)
    assert "Same measure" in text and "Weak stand-in" in text


def test_show_all_lists_every_relevant_variable():
    at = st_testing.AppTest.from_file(str(APP), default_timeout=120).run()
    at.selectbox(key="source").select("BRFSS:MEDCOST1").run()
    best = len(at.code)
    at.selectbox(key="show").select("All relevant variables").run()
    assert not at.exception
    assert len(at.code) > best
