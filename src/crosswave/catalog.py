"""Catalog: loads derived + curated data, builds the graph and index, and searches.

Search follows the graph: direct token hits -> their wave lineage -> concepts.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from .graph import MEASURES, NEXT_WAVE, Graph
from .index import InvertedIndex, tokenize
from .models import Break, Concept, Coverage, Variable

MIN_MEASURES_WEIGHT = 0.3


@dataclass(frozen=True)
class SearchHit:
    """A search result. `via` in {direct, lineage, concept} says how it was reached."""

    variable: Variable
    via: str


def load_breaks(path: Path) -> list[Break]:
    rows = yaml.safe_load(Path(path).read_text()) or []
    return [Break(r["dataset"], int(r["year"]), r["kind"], r["severity"], r["description"],
                  r.get("citation", ""), tuple(r.get("applies_to") or ())) for r in rows]


class Catalog:
    """All variables, their graph, token index, concepts, and break registry.

    Invariants: every Variable appears once in `graph` under key var_id; PSID series
    chain only asked waves in ascending year order; variables with empty coverage
    are never added.
    """

    def __init__(self) -> None:
        self.graph = Graph()
        self.index = InvertedIndex()
        self.breaks: list[Break] = []
        self.concepts: dict[str, Concept] = {}
        self.value_labels: dict[str, dict[str, str]] = {}
        self.variables: dict[str, Variable] = {}
        self.series: dict[str, list[str]] = {}  # series_id -> var_ids in year order

    @classmethod
    def load(cls, derived_dir: Path, curated_dir: Path) -> "Catalog":
        cat = cls()
        derived_dir, curated_dir = Path(derived_dir), Path(curated_dir)
        for rec in json.loads((derived_dir / "gss_vars.json").read_text()):
            if not rec["years"]:
                continue
            cat._add(Variable(f"GSS:{rec['name'].lower()}", "GSS", rec["name"].lower(),
                              rec["label"], Coverage(rec["years"])))
            cat.value_labels[f"GSS:{rec['name'].lower()}"] = rec.get("value_labels", {})
        for s in json.loads((derived_dir / "psid_lineage.json").read_text()):
            prev = None
            for wv in s["waves"]:
                name = wv["name"].upper()
                var = Variable(f"PSID:{name}", "PSID", name, wv["label"],
                               Coverage([wv["year"]]), s["series_id"])
                if var.var_id in cat.variables:  # same ER name listed in two series: first wins
                    continue
                cat._add(var)
                cat.series.setdefault(s["series_id"], []).append(var.var_id)
                if prev is not None:
                    cat.graph.add_edge(prev, var.var_id, NEXT_WAVE)
                prev = var.var_id
        cat.breaks = load_breaks(curated_dir / "breaks.yaml")
        for c in yaml.safe_load((curated_dir / "concepts.yaml").read_text()) or []:
            cat._add_concept(Concept(c["id"], c["label"], tuple(c["synonyms"])))
        return cat

    def _add(self, var: Variable) -> None:
        self.graph.add_vertex(var.var_id, "variable", var)
        self.variables[var.var_id] = var
        self.index.add(var.var_id, f"{var.name} {var.label}")

    def _add_concept(self, c: Concept) -> None:
        self.concepts[c.concept_id] = c
        key = f"concept:{c.concept_id}"
        self.graph.add_vertex(key, "concept", c)
        best: dict[str, float] = {}
        for syn in c.synonyms:
            st = set(tokenize(syn))
            for vid in self.index.search(syn):
                lt = set(tokenize(self.variables[vid].label))
                if st <= lt:
                    best[vid] = max(best.get(vid, 0.0), len(st) / len(lt))
        for vid, w in best.items():
            if w >= MIN_MEASURES_WEIGHT:
                self.graph.add_edge(vid, key, MEASURES, w)

    def concepts_of(self, var_id: str) -> list[str]:
        return [v.key for v, _ in self.graph.neighbors(var_id, MEASURES)]

    def lineage(self, var_id: str) -> list[Variable]:
        return self.graph.lineage(var_id)

    def coverage_of(self, var_id: str) -> Coverage:
        """Union of coverages over the variable's whole lineage."""
        cov = Coverage()
        for v in self.graph.lineage(var_id):
            cov = cov | v.coverage
        return cov

    def search(self, query: str) -> list[SearchHit]:
        """Direct token hits, then their lineage, then concept members. Deduped, direct first."""
        q = set(tokenize(query))
        if not q:
            return []
        hits: dict[str, SearchHit] = {}

        def add(v: Variable, via: str) -> None:
            hits.setdefault(v.var_id, SearchHit(v, via))

        exact = query.strip().lower()
        direct = sorted(self.index.search(query),
                        key=lambda vid: (self.variables[vid].name.lower() != exact, vid))
        for vid in direct:
            add(self.variables[vid], "direct")
        for vid in direct:
            for v in self.graph.lineage(vid):
                add(v, "lineage")
        concept_keys: list[str] = []
        for c in self.concepts.values():
            if any(q <= set(tokenize(t)) for t in (c.label, *c.synonyms)):
                concept_keys.append(f"concept:{c.concept_id}")
        for vid in direct:
            concept_keys.extend(self.concepts_of(vid))
        for key in dict.fromkeys(concept_keys):
            members = [(e["weight"], v.payload) for v, e in self.graph.predecessors(key, MEASURES)
                       if e["weight"] >= MIN_MEASURES_WEIGHT]
            for _, v in sorted(members, key=lambda m: (-m[0], m[1].var_id)):  # best match first
                add(v, "concept")
        return list(hits.values())
