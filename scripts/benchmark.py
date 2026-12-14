"""Time inverted index vs flat scan, and graph lineage vs label-guessing, at N = 1k, 5k, full.

Writes docs/benchmark.md. Run: python scripts/benchmark.py
"""
from __future__ import annotations

import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from crosswave.baseline import flat_search  # noqa: E402
from crosswave.catalog import Catalog  # noqa: E402
from crosswave.index import InvertedIndex, tokenize  # noqa: E402


def make_queries(variables, n=50, seed=7):
    rng = random.Random(seed)
    qs = []
    while len(qs) < n:
        toks = tokenize(rng.choice(variables).label)
        if len(toks) >= 2:
            qs.append(" ".join(rng.sample(toks, 2)))
    return qs


def time_search(variables, queries):
    ix = InvertedIndex()
    for v in variables:
        ix.add(v.var_id, f"{v.name} {v.label}")
    t = time.perf_counter()
    res_ix = [ix.search(q) for q in queries]
    t_ix = time.perf_counter() - t
    t = time.perf_counter()
    res_flat = [flat_search(variables, q) for q in queries]
    t_flat = time.perf_counter() - t
    assert res_ix == res_flat, "index and scan disagree"
    # fairer baseline: tokenize labels once up front, then scan token sets per query
    pre = [(v.var_id, set(tokenize(f"{v.name} {v.label}"))) for v in variables]
    t = time.perf_counter()
    qsets = [set(tokenize(q)) for q in queries]
    res_pre = [{vid for vid, toks in pre if qs <= toks} for qs in qsets]
    t_pre = time.perf_counter() - t
    assert res_pre == res_ix
    return t_ix, t_flat, t_pre


def guess_lineage(variables, var):
    """Label-guess alternative: same label after dropping digits, found by scanning everything."""
    key = re.sub(r"\d+", "", var.label).strip()
    return [v for v in variables if re.sub(r"\d+", "", v.label).strip() == key]


def lineage_stats(cat, series_ids, variables):
    t = time.perf_counter()
    n_graph = sum(len(cat.lineage(f"PSID:{s}")) for s in series_ids)
    t_graph = time.perf_counter() - t
    t = time.perf_counter()
    n_guess = sum(len(guess_lineage(variables, cat.variables[f"PSID:{s}"])) for s in series_ids)
    t_guess = time.perf_counter() - t
    return n_graph, n_guess, t_graph, t_guess


def main() -> None:
    cat = Catalog.load(ROOT / "data" / "derived", ROOT / "data" / "curated")
    allv = list(cat.variables.values())
    random.Random(1).shuffle(allv)
    lines = ["# Benchmark", "",
             f"Catalog: {len(allv):,} variables. 50 two-token queries; index and scan results verified equal.", "",
             "| N | index (ms) | flat scan, re-tokenizing (ms) | flat scan, pre-tokenized (ms) | speedup vs pre-tokenized |", "|---|---|---|---|---|"]
    for n in (1000, 5000, len(allv)):
        t_ix, t_flat, t_pre = time_search(allv[:n], make_queries(allv[:n]))
        lines.append(f"| {n:,} | {t_ix*1000:.2f} | {t_flat*1000:.1f} | {t_pre*1000:.1f} | {t_pre/max(t_ix,1e-9):.0f}x |")
    series = [s for s in ("ER30003", "ER30010", "ER30004", "ER30293") if f"PSID:{s}" in cat.variables]
    # start from the last wave so label-guess must cross the HEAD -> REFERENCE PERSON rename
    last = {s: cat.lineage(f"PSID:{s}")[-1].name for s in series}
    g, q, tg, tq = lineage_stats(cat, list(last.values()), allv)
    lines += ["", "## Lineage: graph walk vs label-guess scan", "",
              f"Starting from the latest wave of {len(series)} PSID series ({', '.join(series)}):", "",
              "| method | waves found | time (ms) |", "|---|---|---|",
              f"| graph NEXT_WAVE walk | {g} | {tg*1000:.2f} |",
              f"| label-guess scan (digits stripped) | {q} | {tq*1000:.1f} |", ""]
    out = ROOT / "docs" / "benchmark.md"
    out.write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
