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
