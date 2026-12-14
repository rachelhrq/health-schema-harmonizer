"""CrossWave Streamlit interface. All logic lives in src/crosswave; this file only lays out pages."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from crosswave.catalog import Catalog  # noqa: E402
from crosswave.export import pandas_snippet, plan_rows  # noqa: E402
from crosswave.planner import assess_range, plan  # noqa: E402
from crosswave.recodes import load_recodes  # noqa: E402

PAGES = ["Concept search", "Variable detail", "Pooling planner", "Insight"]
BADGE = {"safe": ":green[SAFE]", "unverified": ":gray[UNVERIFIED]",
         "caution": ":orange[CAUTION]", "unsafe": ":red[UNSAFE]"}
MAX_ROWS = 500


@st.cache_resource(show_spinner="Loading catalog...")
def get_catalog() -> Catalog:
    return Catalog.load(ROOT / "data" / "derived", ROOT / "data" / "curated")


@st.cache_data
def get_recodes():
    return load_recodes(ROOT / "data" / "curated" / "recodes.yaml", get_catalog())


def span_text(cov) -> str:
    s = cov.span()
    return "-" if s is None else f"{s[0]}-{s[1]} ({len(cov)} yrs)"


def root_hits(cat: Catalog, query: str, dataset: str | None = None):
    """Search hits collapsed to one entry per PSID series (its first wave) or GSS variable."""
    seen, out = set(), []
    for h in cat.search(query):
        v = h.variable
        if dataset and v.dataset != dataset:
            continue
        key = f"{v.dataset}:{v.series_id}" if v.series_id else v.var_id
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
    return out


def page_search(cat: Catalog) -> None:
    st.header("Concept search")
    st.caption("Find GSS and PSID variables for a concept. 'via' shows how each was reached: "
               "direct label match, wave lineage, or a shared concept.")
    q = st.text_input("Concept or label words", "relation reference person")
    if not q.strip():
        return
    hits = cat.search(q)
    if not hits:
        st.info("No variables match those words.")
        return
    st.write(f"{len(hits):,} variables found" + (f" (showing first {MAX_ROWS})" if len(hits) > MAX_ROWS else ""))
    df = pd.DataFrame([{"dataset": h.variable.dataset, "variable": h.variable.name,
                        "label": h.variable.label, "years": span_text(h.variable.coverage),
                        "via": h.via} for h in hits[:MAX_ROWS]])
    for ds in ("GSS", "PSID"):
        part = df[df.dataset == ds]
        st.subheader(f"{ds} ({(pd.Series([h.variable.dataset for h in hits]) == ds).sum():,})")
        st.dataframe(part.drop(columns="dataset"), hide_index=True, use_container_width=True)


def page_detail(cat: Catalog) -> None:
    st.header("Variable detail")
    q = st.text_input("Find a variable", "educ", key="detail_q")
    hits = root_hits(cat, q)[:200]
    if not hits:
        st.info("No variables match.")
        return
    choice = st.selectbox("Variable", [h.variable.var_id for h in hits],
                          format_func=lambda i: f"{i} - {cat.variables[i].label[:70]}")
    chain = cat.lineage(choice)
    cov = cat.coverage_of(choice)
    st.subheader(chain[0].label if len(chain) == 1 else f"{chain[-1].label} ({len(chain)} waves)")
    st.write(f"Years asked: {span_text(cov)}")
    st.dataframe(pd.DataFrame([{"year": y, "name": v.name, "label": v.label}
                               for v in chain for y in v.coverage]), hide_index=True,
                 use_container_width=True)
    st.bar_chart(pd.Series(1, index=cov.years, name="asked"))
    verdict, brks = assess_range(cat, choice, cov)
    st.write(f"Whole-range verdict: {BADGE[verdict]}")
    for b in brks:
        st.markdown(f"- **{b.year} {b.kind} ({b.severity})**: {b.description}  \n  _Source: {b.citation}_")
    if cat.value_labels.get(choice):
        with st.expander("Value labels"):
            st.json(cat.value_labels[choice])


def page_planner(cat: Catalog) -> None:
    st.header("Pooling planner")
    cols = st.columns(2)
    picks = []
    for col, ds, default in zip(cols, ("GSS", "PSID"), ("educ", "years school completed")):
        with col:
            q = st.text_input(f"{ds} variable search", default, key=f"plan_{ds}")
            hits = root_hits(cat, q, ds)[:100]
            if not hits:
                st.info(f"No {ds} variable matches.")
                return
            picks.append(st.selectbox(f"{ds} variable", [h.variable.var_id for h in hits],
                                      key=f"pick_{ds}",
                                      format_func=lambda i: f"{i} - {cat.variables[i].label[:50]}"))
    p = plan(cat, picks, get_recodes())
    st.subheader(f"Verdict: {BADGE[p.verdict]}")
    st.write(f"Overlap window: {span_text(p.overlap)}"
             + (f" - years {p.overlap.years}" if 0 < len(p.overlap) <= 40 else ""))
    for vid, segs in p.segments.items():
        if segs:
            st.write(f"{vid} poolable segments: " + " | ".join(span_text(s) for s in segs))
    if p.reasons:
        st.markdown("**Reasons**")
        for r in p.reasons:
            st.markdown(f"- {r}")
    for m in p.recodes:
        with st.expander(f"Recode map {m.source_var} -> {m.target_var}"):
            st.json(m.mapping)
            st.caption(f"{m.citation}. {m.notes}")
    rows = plan_rows(p)
    st.download_button("Download CSV", pd.DataFrame(rows).to_csv(index=False), "crosswave_plan.csv",
                       "text/csv")
    st.code(pandas_snippet(p), language="python")


def page_insight(cat: Catalog) -> None:
    st.header("Insight: how much of each concept is safe to pool?")
    st.caption("For each curated concept: the share of its variable series whose full year range "
               "crosses a documented break (so a keyword search would present them as poolable).")
    rows = []
    for cid, c in cat.concepts.items():
        for ds in ("GSS", "PSID"):
            seen = {}
            for v in cat.graph.concept_members(f"concept:{cid}", 0.3):
                if v.dataset == ds:
                    seen.setdefault(v.series_id or v.var_id, v)
            n = len(seen)
            flagged = sum(assess_range(cat, v.var_id, cat.coverage_of(v.var_id))[0] != "safe"
                          for v in seen.values())
            if n:
                rows.append({"concept": c.label, "dataset": ds, "series": n, "flagged": flagged,
                             "share flagged": round(flagged / n, 2)})
    df = pd.DataFrame(rows)
    st.dataframe(df, hide_index=True, use_container_width=True)
    if not df.empty:
        st.bar_chart(df.pivot(index="concept", columns="dataset", values="share flagged"))


def main() -> None:
    st.set_page_config(page_title="CrossWave", layout="wide")
    st.sidebar.title("CrossWave")
    st.sidebar.caption("GSS x PSID variable discovery and pooling safety")
    page = st.sidebar.radio("Page", PAGES)
    cat = get_catalog()
    {"Concept search": page_search, "Variable detail": page_detail,
     "Pooling planner": page_planner, "Insight": page_insight}[page](cat)


main()
