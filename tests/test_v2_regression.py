"""Guard: the original three-survey crosswalk results must never change silently."""
import json
from pathlib import Path

import pytest

from harmonizer.crosswalk import find_crosswalk
from harmonizer.mappings import build_graph

GOLDEN = Path(__file__).parent / "golden" / "v2_paths.json"


def test_v2_paths_unchanged():
    golden = json.loads(GOLDEN.read_text())
    keep = set(golden["surveys"])
    graph = build_graph()
    checked = 0
    for key, expected in golden["paths"].items():
        uid, survey = key.split("->")
        if uid.split(":")[0] not in keep or survey not in keep:
            continue
        paths = find_crosswalk(graph, uid, survey, 0.0, 4)
        got = [[p.target.uid, round(p.confidence, 6), p.hops] for p in paths]
        assert got == expected, key
        checked += 1
    assert checked == len(golden["paths"])
