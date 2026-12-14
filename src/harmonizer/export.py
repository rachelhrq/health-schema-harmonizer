"""Take-away artefacts: a harmonized long-format table and runnable pandas code.

A crosswalk is only useful if the researcher can leave with it. The snippet is deliberately
plain pandas with the real variable codes and the real recode table written out, so it runs
against their own extract without this package installed.
"""
from __future__ import annotations

import pandas as pd

from .crosswalk import CrosswalkPath
from .graph import SchemaAlignmentGraph
from .models import AlignmentEdge, DerivationEdge
from .prevalence import WEIGHT_COLUMN, harmonize_column


def harmonized_frame(graph: SchemaAlignmentGraph, frames: dict[str, pd.DataFrame],
                     construct_id: str) -> pd.DataFrame:
    """Long-format table: one row per respondent per survey, raw code beside canonical value."""
    out = []
    for survey in sorted(frames):
        df = frames[survey]
        edges = [e for e in graph.edges_from_construct(construct_id) if e.survey == survey]
        if not edges:
            continue
        edge = max(edges, key=lambda e: e.confidence)
        codes = [v.code for v in edge.source_vars if v.code in df.columns]
        if len(codes) != len(edge.source_vars):
            continue
        values = harmonize_column(df, edge)
        weight_col = WEIGHT_COLUMN.get(survey)
        weights = df[weight_col] if weight_col in df.columns else pd.Series(
            [None] * len(df), index=df.index)
        raw = df[codes].apply(
            lambda r: ";".join(f"{c}={r[c]}" for c in codes), axis=1) if codes else ""
        out.append(pd.DataFrame({
            "survey": survey,
            "source_variables": ", ".join(v.uid for v in edge.source_vars),
            "raw": raw,
            "harmonized": values.values,
            "weight": weights.values,
        }))
    return (pd.concat(out, ignore_index=True) if out
            else pd.DataFrame(columns=["survey", "source_variables", "raw",
                                       "harmonized", "weight"]))


def pandas_snippet(path: CrosswalkPath) -> str:
    """Generate standalone pandas code reproducing one crosswalk."""
    src, dst = path.source, path.target
    header = [
        f"# Crosswalk {src.uid} -> {dst.uid}",
        f"# Route: {' -> '.join(path.node_uids)}",
        f"# Path confidence: {path.confidence:.3f}",
    ]
    if path.is_proxy:
        header.append("# WARNING: this is a proxy route, not an exact alignment. The two")
        header.append("# variables do not measure the same thing; check the notes before use.")
    if path.unit_mismatch:
        header.append(f"# WARNING: unit mismatch, {src.unit_of_analysis} vs "
                      f"{dst.unit_of_analysis} level.")
    for edge in path.edges:
        if isinstance(edge, AlignmentEdge):
            label = edge.construct.construct_id
        elif isinstance(edge, DerivationEdge):
            label = (f"derive {edge.source.construct_id} -> {edge.target.construct_id} "
                     f"(information kept: {edge.confidence:.2f})")
        else:
            label = f"lineage {edge.source.uid} -> {edge.target.uid}"
        if edge.notes or not isinstance(edge, AlignmentEdge):
            header.append(f"# {label}: {edge.notes}".rstrip(": "))
    body = f'''
import pandas as pd

SOURCE_MISSING = {sorted(src.sentinels)!r}   # {src.survey} {src.code}
TARGET_MISSING = {sorted(dst.sentinels)!r}   # {dst.survey} {dst.code}


def recode_source(value):
    """Map {src.uid} into the canonical domain of {path.constructs[0]}."""
    if pd.isna(value) or value in SOURCE_MISSING:
        return None
    return value


def recode_target(value):
    """Map {dst.uid} into the canonical domain of {path.constructs[-1]}."""
    if pd.isna(value) or value in TARGET_MISSING:
        return None
    return value


source = pd.read_csv("{src.survey.lower()}_sample.csv.gz")
target = pd.read_csv("{dst.survey.lower()}_sample.csv.gz")
source["harmonized"] = source["{src.code}"].map(recode_source)
target["harmonized"] = target["{dst.code}"].map(recode_target)
'''
    return "\n".join(header) + "\n" + body
