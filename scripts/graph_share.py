"""Print how many cross-survey answers need graph search rather than a flat lookup.

Usage:  python scripts/graph_share.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from harmonizer.mappings import build_graph  # noqa: E402
from harmonizer.share import graph_only_share  # noqa: E402

if __name__ == "__main__":
    graph = build_graph()
    r = graph_only_share(graph)
    print(f"{graph!r}")
    print(f"reachable (source, target) pairs: {r.total}")
    print(f"only the graph finds:             {r.graph_only}  ({r.share:.1%})  [vs a flat construct index]")
    r2 = graph_only_share(graph, lineage_aware=True)
    print(f"only the graph finds:             {r2.graph_only}  ({r2.share:.1%})  [vs a flat index that also follows lineage]")
