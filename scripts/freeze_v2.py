"""Write tests/golden/v2_paths.json: every v2 crosswalk result, frozen before v3 changes.

Run once on the unmodified v2 graph. tests/test_v2_regression.py then guards that nothing in
the original three-survey behaviour changes silently.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from harmonizer.crosswalk import find_crosswalk  # noqa: E402
from harmonizer.mappings import build_graph  # noqa: E402

GOLDEN = ROOT / "tests" / "golden" / "v2_paths.json"


def snapshot(graph, surveys=None) -> dict:
    """``{"SRC->SURVEY": [[target_uid, confidence, hops], ...]}`` over every source."""
    out = {}
    for uid, var in sorted(graph.variables.items()):
        for survey in graph.surveys():
            if survey == var.survey or (surveys and survey not in surveys):
                continue
            paths = find_crosswalk(graph, uid, survey, 0.0, 4)
            out[f"{uid}->{survey}"] = [
                [p.target.uid, round(p.confidence, 6), p.hops] for p in paths]
    return out


if __name__ == "__main__":
    snap = snapshot(build_graph())
    GOLDEN.write_text(json.dumps(
        {"surveys": ["PSID", "BRFSS", "MEPS"], "paths": snap}, indent=1, sort_keys=True))
    print(sum(len(v) for v in snap.values()), "targets in", len(snap), "queries")
