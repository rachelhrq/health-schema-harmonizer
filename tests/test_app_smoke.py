from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
PAGES = ["Concept search", "Variable detail", "Pooling planner", "Insight"]


@pytest.mark.parametrize("page", PAGES)
def test_each_page_renders(page):
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.header[0].value


def test_search_page_shows_lineage_hit():
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    assert any("variables found" in m.value for m in at.markdown)


def test_planner_defaults_give_a_verdict():
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.sidebar.radio[0].set_value("Pooling planner").run()
    assert not at.exception
    assert any("Verdict" in s.value for s in at.subheader)
