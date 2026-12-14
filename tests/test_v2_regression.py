"""Guard: the original three-survey crosswalk results must never change silently."""
import json
from pathlib import Path

import pytest

from harmonizer.crosswalk import find_crosswalk
from harmonizer.mappings import build_graph

GOLDEN = Path(__file__).parent / "golden" / "v2_paths.json"

#: variables that had no route in v2 and were later given constructs (age). Their results are
#: expected to change; every other source must come out exactly as frozen.
NEWLY_ALIGNED = {"PSID:ER35104", "MEPS:AGE23X", "BRFSS:_AGEG5YR"}


def test_v2_paths_unchanged():
    golden = json.loads(GOLDEN.read_text())
    keep = set(golden["surveys"])
    graph = build_graph()
    checked = 0
    for key, expected in golden["paths"].items():
        uid, survey = key.split("->")
        if uid.split(":")[0] not in keep or survey not in keep:
            continue
        if uid in NEWLY_ALIGNED:
            assert expected == [], f"{key} had a route in v2; it is not newly aligned"
            continue
        paths = find_crosswalk(graph, uid, survey, 0.0, 4)
        got = [[p.target.uid, round(p.confidence, 6), p.hops] for p in paths]
        assert got == expected, key
        checked += 1
    assert checked == len(golden["paths"]) - sum(
        1 for k in golden["paths"] if k.split("->")[0] in NEWLY_ALIGNED)
