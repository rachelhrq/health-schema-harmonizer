"""Draw crosswalk routes as a Graphviz DOT string.

Streamlit renders DOT in the browser, so no Graphviz installation is needed.
"""
from __future__ import annotations

from textwrap import shorten

from .confidence import band_for
from .models import DerivationEdge, LineageEdge

SURVEY_FILL = {"PSID": "#e8d8f5", "BRFSS": "#d6e9f8", "MEPS": "#d9f0dc", "NHIS": "#fbe5c8"}


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def route_dot(paths) -> str:
    """One left-to-right diagram of all ``paths``; shared steps are drawn once.

    Boxes are variables (coloured by survey), ovals are shared concepts, the thick border
    is the starting variable and arrow colour is the confidence band.
    """
    nodes: dict[str, str] = {}
    edges: dict[tuple[str, str], str] = {}
    for path in paths:
        variables = {path.source.uid: path.source, path.target.uid: path.target}
        for edge in path.edges:
            for v in (getattr(edge, "source_vars", None)
                      or ((edge.source, edge.target) if isinstance(edge, LineageEdge) else ())):
                variables[v.uid] = v
        for uid in path.node_uids:
            if uid in variables:
                label = _quote(f"{uid}\n{shorten(variables[uid].label, 46, placeholder='…')}").replace("\n", "\\n")
                width = 3 if uid == path.source.uid else 1
                nodes[uid] = (f'label={label}, shape=box, style="rounded,filled", '
                              f'fillcolor="{SURVEY_FILL[variables[uid].survey]}", '
                              f'penwidth={width}')
            else:
                nodes[uid] = (f'label={_quote(uid)}, shape=ellipse, style=filled, '
                              'fillcolor="#eeeeee"')
        for a, b, edge in zip(path.node_uids, path.node_uids[1:], path.edges):
            color = band_for(edge.confidence).color
            style = ("dashed" if isinstance(edge, LineageEdge)
                     else "dotted" if isinstance(edge, DerivationEdge) else "solid")
            edges[a, b] = (f'label="{edge.confidence:.2f}", color="{color}", '
                           f'fontcolor="{color}", style={style}, penwidth=2')
    lines = ["digraph routes {", "  rankdir=LR;", '  bgcolor="white";',
             "  node [fontname=Helvetica, fontsize=11];",
             "  edge [fontname=Helvetica, fontsize=11];"]
    lines += [f"  {_quote(n)} [{attrs}];" for n, attrs in nodes.items()]
    lines += [f"  {_quote(a)} -> {_quote(b)} [{attrs}];" for (a, b), attrs in edges.items()]
    return "\n".join([*lines, "}"])
