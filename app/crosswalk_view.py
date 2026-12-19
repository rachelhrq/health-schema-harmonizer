"""The Crosswalk Finder: browse and search variables, read the ruler, see routes drawn."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from harmonizer.baseline import FlatConstructIndex, PairwiseMappingTable
from harmonizer.catalog import AREA_ORDER, SORTS, catalog_entries, search
from harmonizer.confidence import BANDS, band_for, links_kept
from harmonizer.crosswalk import diagnose, find_all, find_crosswalk
from harmonizer.diagram import route_dot
from harmonizer.export import pandas_snippet
from harmonizer.models import BASE_WAVE, WAVES, AlignmentEdge, DerivationEdge

BEST = "Best match in each survey"
ALL = "All relevant variables"


def confidence_ruler(graph, threshold: float) -> None:
    """A 0-1 scale with the named bands, a marker at ``threshold`` and what each means."""
    bands = pd.DataFrame([{"band": b.name, "low": b.low, "high": b.high,
                           "mid": (b.low + b.high) / 2} for b in BANDS])
    x = alt.X("low:Q", scale=alt.Scale(domain=[0, 1]), title="edge confidence")
    colors = alt.Scale(domain=[b.name for b in BANDS], range=[b.color for b in BANDS])
    strip = alt.Chart(bands).mark_bar(size=20).encode(
        x=x, x2="high:Q", color=alt.Color("band:N", scale=colors, legend=None),
        tooltip=["band", "low", "high"])
    marker = alt.Chart(pd.DataFrame({"low": [threshold]})).mark_point(
        shape="triangle-down", size=220, filled=True, color="#111111", opacity=1,
        yOffset=-18, clip=False).encode(x=x)
    st.altair_chart((strip + marker).properties(height=70))
    kept, total = links_kept(graph, threshold)
    st.caption(f"The black triangle marks your minimum: **{threshold:.2f}**. "
               f"{kept} of {total} links are at or above it; the rest are ignored.")
    for b in reversed(BANDS):
        top = "1.00" if b.high == 1.0 else f"under {b.high:.2f}"
        st.markdown(f"<span style='color:{b.color}'>■</span> **{b.name}** "
                    f"({b.low:.2f} to {top}): {b.meaning}", unsafe_allow_html=True)
    st.caption("The minimum applies to each link separately. A route's confidence is its "
               "links multiplied together, so it can be lower than your minimum: "
               "0.90 × 0.90 = 0.81.")


def _picker(graph) -> str | None:
    """Search, filter, sort and browse; return the chosen source variable."""
    st.markdown("#### 1. Choose a source variable")
    earlier = st.checkbox("Start from an earlier wave (2017-2021)", value=False)
    entries = catalog_entries(graph, earlier)
    c1, c2, c3, c4 = st.columns([3, 3, 3, 2])
    query = c1.text_input("Search name, label or question", key="search",
                          placeholder="e.g. diabetes, cost, insurance")
    areas = c2.multiselect("Area", list(AREA_ORDER), key="areas")
    surveys = c3.multiselect("Source survey", list(graph.surveys()), key="surveys")
    sort = c4.selectbox("Sort by", SORTS, key="sort")
    hits = search(entries, query, areas, surveys, sort)
    if not hits:
        st.info("No variable matches. Try fewer words or clear a filter.")
        return None
    with st.expander(f"Browse the {len(hits)} matching variable(s)",
                     expanded=bool(query or areas or surveys)):
        st.dataframe(pd.DataFrame(
            [{"area": e.area, "topic": e.topic, "survey": e.survey, "wave": e.wave,
              "variable": e.uid, "label": e.label} for e in hits]), hide_index=True)
    names = {e.uid: f"{e.area} › {e.uid} — {e.label}" for e in hits}
    return st.selectbox(f"Source variable ({len(hits)} of {len(entries)})", list(names),
                        format_func=names.get, key="source")


def _results(paths) -> None:
    """One diagram, one bar chart and one table for the chosen routes."""
    st.graphviz_chart(route_dot(paths))
    st.caption("Boxes are survey variables, ovals are shared concepts. Arrow colour matches "
               "the ruler. Solid = same concept, dashed = another year, dotted = one-way "
               "conversion. The thick box is where you started.")
    scores = pd.DataFrame([{"survey": p.target.survey, "wave": p.target.wave,
                            "target": p.target.uid, "label": p.target.label,
                            "route confidence": round(p.confidence, 3),
                            "band": band_for(p.confidence).name,
                            "match": "proxy" if p.is_proxy else "exact" if p.is_direct
                            else "indirect"} for p in paths])
    colors = alt.Scale(domain=[b.name for b in BANDS], range=[b.color for b in BANDS])
    st.altair_chart(alt.Chart(scores).mark_bar().encode(
        x=alt.X("route confidence:Q", scale=alt.Scale(domain=[0, 1])),
        y=alt.Y("target:N", sort="-x", title=None, axis=alt.Axis(labelLimit=250)),
        color=alt.Color("band:N", scale=colors, title=None),
        tooltip=["target", "label", "route confidence", "band"]))
    st.dataframe(scores, hide_index=True)
    st.download_button("Download this list (CSV)", scores.to_csv(index=False),
                       file_name="crosswalk_results.csv")


def _route(graph, path, first: bool) -> None:
    badge = "exact" if path.is_direct and not path.is_proxy else "proxy"
    with st.expander(
            f"{path.target.uid} — {path.target.label}  ·  confidence "
            f"{path.confidence:.3f}  ·  {path.hops} hops  ·  {badge}"
            + (f"  ·  {path.derivation_steps} derivation(s)" if path.derivation_steps else "")
            + (f"  ·  {path.lineage_steps} lineage step(s)" if path.lineage_steps else ""),
            expanded=first):
        st.graphviz_chart(route_dot([path]))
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
                         "label": list(var.value_labels.values())}), hide_index=True)
        for edge in path.edges:
            if isinstance(edge, AlignmentEdge):
                label = edge.construct.construct_id
            elif isinstance(edge, DerivationEdge):
                label = f"Derivation {edge.source.construct_id} → {edge.target.construct_id}"
            else:
                label = f"Lineage {edge.source.uid} → {edge.target.uid}"
            if edge.notes:
                st.caption(f"**{label}** — {edge.notes}")
        st.download_button("Download pandas recoding snippet", pandas_snippet(path),
                           file_name=f"crosswalk_{path.source.code}_{path.target.code}.py",
                           key=f"dl-{path.target.uid}")


def crosswalk_view(graph) -> None:
    """Find and draw the best routes from one variable to another survey."""
    st.subheader("Find the best route between two surveys")
    source = _picker(graph)
    if source is None:
        return
    st.markdown("**How strict should the match be?**")
    c1, c2 = st.columns([3, 2])
    threshold = c1.slider("Minimum edge confidence", 0.0, 1.0, 0.0, 0.05)
    max_hops = c2.radio("Search depth", [2, 4], index=1, horizontal=True,
                        format_func=lambda h: "Direct only" if h == 2 else "Allow bridge")
    with st.expander("What does the confidence mean?", expanded=True):
        confidence_ruler(graph, threshold)

    st.markdown("#### 2. Results")
    c1, c2 = st.columns([3, 2])
    show = c1.selectbox("Show", [BEST, ALL, *graph.surveys()], key="show")
    waves = WAVES if c2.checkbox("Include earlier years (2017-2021)", key="all_years") \
        else (BASE_WAVE,)
    everything = find_all(graph, source, threshold, max_hops, waves)
    if show == ALL:
        paths = everything
    elif show == BEST:
        best = {}
        for p in everything:
            if p.target.survey != source.split(":")[0]:
                best.setdefault(p.target.survey, p)
        paths = list(best.values())
    else:
        paths = [p for p in everything if p.target.survey == show]

    if show in graph.surveys() and waves == (BASE_WAVE,):
        st.caption(diagnose(graph, source, show, threshold, max_hops))
    else:
        st.caption(f"{len(paths)} variable(s) shown.")
    if not paths:
        st.info("No route at this depth and threshold. Lower the threshold, allow a bridge, "
                "or check the Coverage tab — this may be a genuine blind spot.")
    else:
        _results(paths)
        st.markdown("#### 3. Route details")
        for path in paths:
            _route(graph, path, path is paths[0])

    with st.expander("Compare with the alternatives (flat dictionary, pairwise tables)"):
        flat, table = (FlatConstructIndex.from_graph(graph),
                       PairwiseMappingTable.from_graph(graph))
        targets = {p.target.survey for p in paths} - {source.split(":")[0]}
        flat_hits = {u for t in targets for u in flat.lookup(source, t)}
        baseline_hits = {u for t in targets for u, _ in table.lookup(source, t)}
        graph_hits = {p.target.uid for p in paths if p.target.survey in targets}
        missed = sorted(graph_hits - baseline_hits - flat_hits)
        st.write(f"Flat construct dictionary: **{len(flat_hits)}** target(s). "
                 f"Pairwise table: **{len(baseline_hits)}** target(s). "
                 f"Graph search: **{len(graph_hits)}**.")
        if missed:
            st.success("Only the graph finds: " + ", ".join(missed))
        else:
            st.info("Both designs agree on this query; the difference appears where a "
                    "survey lacks the construct entirely.")
