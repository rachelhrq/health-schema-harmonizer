"""Export a PoolingPlan as CSV rows and as a runnable pandas snippet."""
from __future__ import annotations

import csv
from pathlib import Path

from .planner import PoolingPlan

GSS_DTA = "data/raw/gss/36797-0001-Data.dta"
COLUMNS = ["dataset", "var_id", "year", "name", "label", "verdict"]


def plan_rows(plan: PoolingPlan) -> list[dict]:
    """One row per variable per year; restricted to the overlap when there is one."""
    rows = []
    restrict = len(plan.variables) > 1 and bool(plan.overlap)
    for vid, chain in plan.lineages.items():
        for v in chain:
            for y in v.coverage:
                if restrict and y not in plan.overlap:
                    continue
                rows.append({"dataset": v.dataset, "var_id": v.var_id, "year": y, "name": v.name,
                             "label": v.label, "verdict": plan.verdict})
    return sorted(rows, key=lambda r: (r["dataset"], r["year"], r["name"]))


def to_csv(plan: PoolingPlan, path: Path) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(plan_rows(plan))


def pandas_snippet(plan: PoolingPlan) -> str:
    """Python source that loads the planned variables/years and applies curated recodes."""
    rows = plan_rows(plan)
    lines = ["import pandas as pd", "",
             f"# CrossWave verdict: {plan.verdict}"]
    lines += [f"#   {r}" for r in plan.reasons]
    gss = sorted({r["name"] for r in rows if r["dataset"] == "GSS"})
    if gss:
        years = sorted({r["year"] for r in rows if r["dataset"] == "GSS"})
        lines += ["", f"gss = pd.read_stata({GSS_DTA!r}, convert_categoricals=False)",
                  f"gss = gss[gss['year'].isin({years!r})][['year'] + {gss!r}]"]
    psid = {}
    for r in rows:
        if r["dataset"] == "PSID":
            psid.setdefault(r["var_id"].split(":")[1], r["year"])
    if psid:
        by_year = {y: n for n, y in sorted(psid.items(), key=lambda kv: kv[1])}
        lines += ["", "# PSID wave variables (year -> ER name) from the Individual file",
                  f"psid_vars = {by_year!r}"]
    for m in plan.recodes:
        lines += ["", f"# recode {m.source_var} -> {m.target_var}  [{m.citation}]",
                  f"recode_{m.concept_id} = {m.mapping!r}"]
    return "\n".join(lines) + "\n"
