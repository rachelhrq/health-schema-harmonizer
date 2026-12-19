"""Streamlit views for series over time and survey islands.

Kept apart from ``streamlit_app.py`` so that file stays readable. Each function draws into
the current Streamlit container and takes everything it needs as arguments.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from crosswalk_view import confidence_ruler
from harmonizer.islands import survey_islands
from harmonizer.series import series_for


def series_view(graph, studies) -> None:
    """One survey's variable for a topic, followed across 2017-2023 with breaks flagged."""
    st.subheader("A topic across years")
    st.write("Pick a topic and a survey. Each row is one wave of the same question, linked to "
             "the next by a confidence. A link below 0.8 is a **break**: read the note before "
             "comparing across it.")
    c1, c2 = st.columns([3, 2])
    with c1:
        construct = st.selectbox("Topic", sorted(graph.constructs), key="series_construct")
    with c2:
        survey = st.selectbox("Survey", list(graph.surveys()), key="series_survey")
    series = series_for(graph, construct, survey)
    if not series:
        st.info(f"{survey} has no variable for {construct}; see the Coverage tab.")
        return
    for s in series:
        last = s.points[-1].variable
        with st.expander(f"{last.uid} — {last.label}  ·  series confidence {s.confidence:.3f}"
                         f"  ·  {len(s.breaks)} break(s)", expanded=len(series) == 1):
            rows = []
            for p in s.points:
                meta = studies.get((p.variable.survey, p.variable.wave))
                rows.append({
                    "wave": p.variable.wave,
                    "variable": p.variable.code,
                    "label": p.variable.label,
                    "link confidence": None if p.link is None else p.link.confidence,
                    "break": "" if p.link is None or not p.link.is_break else "break",
                    "what changed": "" if p.link is None else p.link.notes,
                    "weight": meta.weight_variable if meta else "",
                })
            st.dataframe(pd.DataFrame(rows), hide_index=True)
            for p in s.points:
                meta = studies.get((p.variable.survey, p.variable.wave))
                if meta and meta.comparability_notes:
                    st.caption(f"**{p.variable.wave} study note** — {meta.comparability_notes}")


def islands_view(graph) -> None:
    """Groups of variables connected by alignment edges at or above a confidence threshold."""
    st.subheader("Islands of comparability")
    st.write("Two variables are on the same island when a chain of alignments connects them. "
             "Raise the threshold to see which connections rest on weak links.")
    threshold = st.slider("Minimum edge confidence", 0.0, 1.0, 0.0, 0.05, key="island_threshold")
    confidence_ruler(graph, threshold)
    base = {uid for uid, v in graph.variables.items() if v.wave == 2023}
    islands = [i & base for i in survey_islands(graph, threshold)]
    islands = [i for i in islands if i]
    st.caption(f"{len(islands)} island(s) among the {len(base)} current-wave variables.")
    for island in sorted(islands, key=lambda i: (-len(i), min(i))):
        surveys = sorted({u.split(":")[0] for u in island})
        with st.expander(f"{len(island)} variable(s) across {', '.join(surveys)}",
                         expanded=len(island) > 1 and len(islands) <= 6):
            st.write(", ".join(sorted(island)))
