import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark import make_queries  # noqa: E402
from crosswave.baseline import flat_search  # noqa: E402
from crosswave.catalog import Catalog  # noqa: E402


@pytest.mark.slow
def test_index_faster_than_scan_at_scale():
    cat = Catalog.load(ROOT / "data" / "derived", ROOT / "data" / "curated")
    variables = list(cat.variables.values())
    queries = make_queries(variables, 50)
    assert len(variables) > 10_000
    t = time.perf_counter()
    got = [cat.index.search(q) for q in queries]
    t_ix = time.perf_counter() - t
    t = time.perf_counter()
    want = [flat_search(variables, q) for q in queries]
    t_flat = time.perf_counter() - t
    assert got == want
    assert t_ix < t_flat / 5, (t_ix, t_flat)
