"""Cross-Survey Health Schema Harmonizer - Streamlit interface.

Five ways to explore the data, each exercising the alignment graph:

1. Crosswalk Finder        - Dijkstra path search across surveys, conversions and years.
2. Coverage & Blind Spots  - one pass over construct_to_vars.
3. Prevalence Explorer     - recode microdata through the graph and compare surveys.
4. Series Over Time        - one survey's variable followed back through earlier waves.
5. Survey Islands          - connected components of the alignment graph.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app"))

from harmonizer.baseline import FlatConstructIndex, PairwiseMappingTable  # noqa: E402
from harmonizer.coverage import (  # noqa: E402
    confidence_frame,
    coverage_matrix,
    matrix_frame,
)
from harmonizer.crosswalk import diagnose, find_crosswalk  # noqa: E402
from harmonizer.export import harmonized_frame, pandas_snippet  # noqa: E402
from harmonizer.mappings import build_graph, known_gaps  # noqa: E402
from harmonizer.models import BASE_WAVE, AlignmentEdge, DerivationEdge  # noqa: E402
from harmonizer.prevalence import prevalence, prevalence_frame  # noqa: E402
from harmonizer.studies import load_studies  # noqa: E402
from views import islands_view, series_view  # noqa: E402

def _styled(df, fn):
    """Colour a table when pandas styling is available, else return it plain.

    Styling needs jinja2 >= 3.1; an older one is present on some systems, and a cosmetic
    dependency must never stop the interface from starting.
    """
    try:
        return df.style.map(fn)
    except (ImportError, AttributeError):
        return df


DERIVED = ROOT / "data" / "derived"
FILES = {"PSID": "psid_sample.csv.gz", "BRFSS": "brfss_sample.csv.gz",
         "MEPS": "meps_sample.csv.gz", "NHIS": "nhis_sample.csv.gz"}


@st.cache_resource
def load_graph():
    return build_graph(), known_gaps()


@st.cache_data
def load_frames() -> dict[str, pd.DataFrame]:
    out = {}
    for survey, name in FILES.items():
        path = DERIVED / name
        if path.exists():
            out[survey] = pd.read_csv(path)
    return out


st.set_page_config(page_title="Health Schema Harmonizer", layout="wide")
graph, gaps = load_graph()
frames = load_frames()

st.title("Cross-Survey Health Schema Harmonizer")
st.caption("PSID · BRFSS · MEPS · NHIS, 2017-2023 — variable crosswalks, coverage gaps, "
           "harmonized prevalence and multi-year series over a weighted alignment graph.")
studies = load_studies()

with st.sidebar:
    st.header("Loaded")
    for survey in FILES:
        if survey in frames:
            st.success(f"{survey}: {len(frames[survey]):,} records")
        else:
            st.warning(f"{survey}: extract not built")
    st.divider()
    st.metric("Variables", len(graph.variables))
    st.metric("Constructs", len(graph.constructs))
    st.metric("Alignment edges",
              sum(len(v) for v in graph.construct_to_vars.values()))

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["Crosswalk Finder", "Coverage & Blind Spots", "Prevalence Explorer",
     "Series Over Time", "Survey Islands"])

# --------------------------------------------------------------- 1. crosswalk
with tab1:
    st.subheader("Find the best route between two surveys")
    earlier = st.checkbox("Start from an earlier wave (2017-2021)", value=False)
    col1, col2, col3, col4 = st.columns([3, 2, 2, 2])
    with col1:
        source = st.selectbox(
            "Source variable",
            sorted(u for u, v in graph.variables.items() if earlier or v.wave == BASE_WAVE),
            format_func=lambda u: f"{u} — {graph[u].label}")
    with col2:
        target = st.selectbox("Target survey",
                              [s for s in graph.surveys() if s != source.split(":")[0]])
    with col3:
        threshold = st.slider("Minimum edge confidence", 0.0, 1.0, 0.0, 0.05)
    with col4:
        max_hops = st.radio("Search depth", [2, 4],
                            format_func=lambda h: "Direct only" if h == 2 else "Allow bridge",
                            index=1, horizontal=True)

    paths = find_crosswalk(graph, source, target, threshold, max_hops)
    st.caption(diagnose(graph, source, target, threshold, max_hops))
    st.caption("A route can follow a derivation (a one-way conversion such as exact age to an "
               "age band) or lineage (the same variable in another year).")

    if not paths:
        st.info("No route at this depth and threshold. Lower the threshold, allow a bridge, "
                "or check the Coverage tab — this may be a genuine blind spot.")
    for path in paths:
        badge = "exact" if path.is_direct and not path.is_proxy else "proxy"
        with st.expander(
                f"{path.target.uid} — {path.target.label}  ·  confidence "
                f"{path.confidence:.3f}  ·  {path.hops} hops  ·  {badge}"
                + (f"  ·  {path.derivation_steps} derivation(s)" if path.derivation_steps else "")
                + (f"  ·  {path.lineage_steps} lineage step(s)" if path.lineage_steps else ""),
                expanded=path is paths[0]):
            st.code(" → ".join(path.node_uids), language=None)
            if path.is_proxy:
                st.warning("Proxy route: these variables do not measure the same thing.")
            if path.unit_mismatch:
                st.error(f"Unit mismatch: {path.source.unit_of_analysis} vs "
                         f"{path.target.unit_of_analysis} level.")
            left, right = st.columns(2)
            for col, var in ((left, path.source), (right, path.target)):
                with col:
                    st.markdown(f"**{var.uid}** — {var.label}")
                    st.write(var.question_text or "_no question text_")
                    if var.value_labels:
                        st.dataframe(pd.DataFrame(
                            {"code": list(var.value_labels),
                             "label": list(var.value_labels.values())}),
                            hide_index=True)
            for edge in path.edges:
                if isinstance(edge, AlignmentEdge):
                    label = edge.construct.construct_id
                elif isinstance(edge, DerivationEdge):
                    label = (f"Derivation {edge.source.construct_id} → "
                             f"{edge.target.construct_id}")
                else:
                    label = f"Lineage {edge.source.uid} → {edge.target.uid}"
                if edge.notes:
                    st.caption(f"**{label}** — {edge.notes}")
            st.download_button("Download pandas recoding snippet", pandas_snippet(path),
                               file_name=f"crosswalk_{path.source.code}_{path.target.code}.py",
                               key=f"dl-{path.target.uid}")

    with st.expander("Compare with the alternatives (flat dictionary, pairwise tables)"):
        flat_hits = set(FlatConstructIndex.from_graph(graph).lookup(source, target))
        table = PairwiseMappingTable.from_graph(graph)
        baseline_hits = dict(table.lookup(source, target))
        graph_hits = {p.target.uid: p.confidence for p in paths}
        missed = sorted(set(graph_hits) - set(baseline_hits) - flat_hits)
        st.write(f"Flat construct dictionary: **{len(flat_hits)}** target(s). "
                 f"Pairwise table: **{len(baseline_hits)}** target(s). "
                 f"Graph search: **{len(graph_hits)}**.")
        if missed:
            st.success("Only the graph finds: " + ", ".join(missed))
        else:
            st.info("Both designs agree on this query; the difference appears where a "
                    "survey lacks the construct entirely.")

# ---------------------------------------------------------------- 2. coverage
with tab2:
    st.subheader("Which survey measures what")
    matrix = coverage_matrix(graph, gaps)
    palette = {"exact": "background-color:#1b5e20;color:white",
               "composite": "background-color:#2e5c8a;color:white",
               "proxy": "background-color:#8a6d1f;color:white",
               "missing": "background-color:#7a1f1f;color:white"}
    st.dataframe(_styled(matrix_frame(matrix),
                         lambda v: palette.get(v, "")))
    st.caption("exact = one matching item · composite = several items combined · "
               "proxy = weaker stand-in · missing = the survey does not ask it")

    st.markdown("#### Best alignment confidence")
    st.dataframe(confidence_frame(matrix).style.format("{:.2f}").background_gradient(
        cmap="Greens", vmin=0, vmax=1))

    st.markdown("#### Documented blind spots")
    for gap in gaps:
        st.error(f"**{gap['survey']} has no {gap['construct']}** — {gap['reason']}")

# -------------------------------------------------------------- 3. prevalence
with tab3:
    st.subheader("Harmonized prevalence across surveys")
    if not frames:
        st.warning("No microdata extracts found. Run `python scripts/build_derived.py "
                   "--brfss --meps --psid` first.")
    else:
        c1, c2, c3, c4 = st.columns([3, 2, 2, 2])
        with c1:
            construct = st.selectbox("Construct", sorted(graph.constructs))
        with c2:
            min_age = st.number_input("Minimum age", 0, 100, 18)
        with c3:
            max_age = st.number_input("Maximum age", 0, 120, 120)
        with c4:
            sex = st.selectbox("Sex", [None, 1, 2],
                               format_func=lambda s: {None: "All", 1: "Male",
                                                      2: "Female"}[s])
        results = prevalence(graph, frames, construct, min_age=min_age or None,
                             max_age=max_age if max_age < 120 else None, sex=sex)
        if not results:
            st.info(f"No survey in the loaded extracts measures {construct}.")
        else:
            table = prevalence_frame(results)
            st.dataframe(table, hide_index=True)
            chart = table.set_index("survey")["weighted"].dropna()
            if len(chart):
                st.bar_chart(chart)
            spread = chart.max() / chart.min() if len(chart) > 1 and chart.min() > 0 else None
            if spread and spread > 1.5:
                st.error(f"Estimates differ by {spread:.1f}x across surveys even though the "
                         "schema alignment is high. Read the caveats before comparing.")
            for r in results:
                with st.expander(f"{r.survey} — {', '.join(r.variable_uids)} "
                                 f"(n={r.n:,}, confidence {r.confidence:.2f})"):
                    for caveat in r.caveats:
                        st.caption(f"• {caveat}")
            st.download_button(
                "Download harmonized extract (CSV)",
                harmonized_frame(graph, frames, construct).to_csv(index=False),
                file_name=f"harmonized_{construct}.csv")

# ----------------------------------------------------------------- 4. series
with tab4:
    series_view(graph, studies)

# ----------------------------------------------------------------- 5. islands
with tab5:
    islands_view(graph)
