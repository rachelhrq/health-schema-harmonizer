"""Load the harmonization rules and build the alignment graph from them.

``metadata/schema_mappings.json`` is the single source of truth for which variables exist,
what their codes mean, which codes are missing, and how each survey's items roll up into the
eleven canonical constructs. Keeping it as data rather than code means a new survey is a JSON
edit, which is the practical face of the O(S^2) argument in the spec.
"""
from __future__ import annotations

import json
from pathlib import Path

from .graph import SchemaAlignmentGraph
from .models import (
    BASE_WAVE,
    AlignmentEdge,
    DerivationEdge,
    HealthConstruct,
    LineageEdge,
    SchemaValidationError,
    SurveyVariable,
)
from .recode import DERIVATIONS, domain_guarded, make_recode

DEFAULT_MAPPINGS = Path(__file__).resolve().parents[2] / "metadata" / "schema_mappings.json"


def load_mappings(path: Path = DEFAULT_MAPPINGS) -> dict:
    """Read and lightly validate the mapping table."""
    data = json.loads(Path(path).read_text())
    for key in ("constructs", "variables", "edges"):
        if key not in data:
            raise SchemaValidationError(f"mapping file {Path(path).name} has no {key!r} section")
    data.setdefault("known_gaps", [])
    data.setdefault("lineage", [])
    data.setdefault("derivations", [])
    return data


def build_graph(path: Path = DEFAULT_MAPPINGS) -> SchemaAlignmentGraph:
    """Build the bipartite alignment graph described by the mapping table.

    Raises:
        SchemaValidationError: an edge names a construct or variable that is not declared.
    """
    data = load_mappings(path)
    graph = SchemaAlignmentGraph()

    constructs: dict[str, HealthConstruct] = {}
    for c in data["constructs"]:
        rng = c.get("ordinal_range")
        construct = HealthConstruct(
            c["construct_id"], c["domain"], c["data_type"], c.get("description", ""),
            tuple(rng) if rng else None, c.get("unit_of_analysis", "person"))
        constructs[construct.construct_id] = construct
        graph.add_construct(construct)

    variables: dict[tuple[str, str, int], SurveyVariable] = {}
    meta_by_survey: dict[str, dict[str, dict]] = {}
    for v in data["variables"]:
        variable = SurveyVariable(
            v["survey"], v["code"], v.get("label", ""), v.get("question_text", ""),
            {int(float(k)): s for k, s in v.get("value_labels", {}).items()},
            frozenset(v.get("sentinels", ())), v.get("unit_of_analysis", "person"),
            v.get("wave", BASE_WAVE))
        variables[(v["survey"], v["code"], variable.wave)] = variable
        if variable.wave == BASE_WAVE:  # earlier waves are metadata only: no recode
            meta_by_survey.setdefault(v["survey"], {})[v["code"]] = v
        graph.add_variable(variable)

    for e in data["edges"]:
        if e["construct"] not in constructs:
            raise SchemaValidationError(
                f"edge names undeclared construct {e['construct']!r}")
        try:
            sources = tuple(variables[(e["survey"], c, BASE_WAVE)] for c in e["source_vars"])
        except KeyError as exc:
            raise SchemaValidationError(
                f"edge for {e['construct']} names undeclared variable {exc.args[0]}") from exc
        graph.add_edge(AlignmentEdge(
            sources, constructs[e["construct"]], float(e["confidence"]),
            e.get("notes", ""),
            domain_guarded(make_recode(e["recode"], meta_by_survey[e["survey"]]),
                           constructs[e["construct"]]),
            e.get("kind", "exact")))

    for item in data["lineage"]:
        if not str(item.get("citation", "")).strip():
            raise SchemaValidationError(
                f"lineage {item.get('survey')}:{item.get('source')} has no citation")
        try:
            old = variables[(item["survey"], item["source"], int(item["source_wave"]))]
            new = variables[(item["survey"], item["target"], int(item["target_wave"]))]
        except KeyError as exc:
            raise SchemaValidationError(
                f"lineage names undeclared variable {exc.args[0]}") from exc
        graph.add_lineage(LineageEdge(
            old, new, float(item["confidence"]), item.get("notes", ""), item["citation"],
            bool(item.get("reversible", False)), item.get("kind", "same")))

    for item in data["derivations"]:
        for key in ("source", "target"):
            if item[key] not in constructs:
                raise SchemaValidationError(
                    f"derivation names undeclared construct {item[key]!r}")
        name = item.get("transform", "")
        if name not in DERIVATIONS:
            raise SchemaValidationError(
                f"derivation uses unknown transform {name!r}; known: {sorted(DERIVATIONS)}")
        target = constructs[item["target"]]
        fn = DERIVATIONS[name]
        graph.add_derivation(DerivationEdge(
            constructs[item["source"]], target, float(item["confidence"]),
            item.get("notes", ""),
            lambda value, fn=fn, target=target: (lambda out: out if target.validate(out)
                                                 else None)(fn(value))))
    return graph


def known_gaps(path: Path = DEFAULT_MAPPINGS) -> list[dict]:
    """Constructs a survey genuinely does not measure, with the evidence for each claim."""
    return load_mappings(path)["known_gaps"]
