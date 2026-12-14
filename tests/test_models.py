import pytest
from crosswave.models import Coverage, Variable, Break, worst


def test_coverage_overlap():
    assert Coverage([2016, 2018, 2021]) & Coverage([2017, 2019, 2021]) == Coverage([2021])


def test_split_at_break():
    segs = Coverage([2016, 2018, 2021, 2022]).split_at([2021])
    assert segs == [Coverage([2016, 2018]), Coverage([2021, 2022])]


def _brk(year=2021):
    return Break("GSS", year, "mode", "caution", "d", "cite")


def test_break_affects_only_spanning_ranges():
    b = _brk()
    assert b.affects(Coverage([2018, 2021]))
    assert not b.affects(Coverage([2021, 2022]))
    assert not b.affects(Coverage([2016, 2018]))
    assert not b.affects(Coverage())


def test_variable_id_invariant():
    with pytest.raises(ValueError):
        Variable("GSS:wrong", "GSS", "educ", "x", Coverage([1972]))


def test_worst_verdict():
    assert worst("safe", "caution") == "caution"
    assert worst("safe", "unverified") == "unverified"
    assert worst("unsafe", "caution", "safe") == "unsafe"


def test_bad_severity_rejected():
    with pytest.raises(ValueError):
        Break("GSS", 2021, "mode", "fine", "d", "cite")


def test_break_requires_citation():
    with pytest.raises(ValueError):
        Break("GSS", 2021, "mode", "caution", "d", "  ")
