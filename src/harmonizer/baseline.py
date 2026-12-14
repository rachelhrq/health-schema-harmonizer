"""The alternative design from SPEC section 3.2, implemented so it can be measured.

A pairwise mapping table stores one dictionary per ordered survey pair, mapping a source
variable code directly to a target variable code. It is the design most people reach for
first, it is O(1) to look up, and it is genuinely sufficient when every pair has been written
down. This module builds the most favourable version of it - derived automatically from the
same graph, so it is not a straw man - and the tests then show the two places it gives way.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .graph import SchemaAlignmentGraph


@dataclass
class PairwiseMappingTable:
    """``{(source_survey, target_survey): {source_code: [(target_uid, confidence, construct)]}}``.

    Invariant: every entry was derived from one construct shared by both surveys. Nothing is
    inferred transitively, which is exactly the limitation being measured.
    """

    tables: dict[tuple[str, str], dict[str, list[tuple[str, float, str]]]] = field(
        default_factory=dict)

    @classmethod
    def from_graph(cls, graph: SchemaAlignmentGraph) -> "PairwiseMappingTable":
        """Author every pairwise rule that a direct, shared-construct reading would produce."""
        table = cls()
        for construct_id in graph.constructs:
            edges = graph.edges_from_construct(construct_id)
            for src_edge in edges:
                for dst_edge in edges:
                    if src_edge.survey == dst_edge.survey:
                        continue
                    key = (src_edge.survey, dst_edge.survey)
                    bucket = table.tables.setdefault(key, {})
                    conf = src_edge.confidence * dst_edge.confidence
                    for sv in src_edge.source_vars:
                        entries = bucket.setdefault(sv.code, [])
                        for dv in dst_edge.source_vars:
                            entries.append((dv.uid, conf, construct_id))
        return table

    def lookup(self, source_uid: str, target_survey: str,
               construct: str | None = None) -> list[tuple[str, float]]:
        """Best confidence per target variable, or ``[]`` when no rule was authored."""
        survey, _, code = source_uid.partition(":")
        entries = self.tables.get((survey, target_survey), {}).get(code, [])
        best: dict[str, float] = {}
        for uid, conf, cid in entries:
            if construct is not None and cid != construct:
                continue
            best[uid] = max(best.get(uid, 0.0), conf)
        return sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))

    @property
    def n_tables(self) -> int:
        return len(self.tables)

    @property
    def n_rules(self) -> int:
        return sum(len(entries) for t in self.tables.values() for entries in t.values())


def rule_counts(surveys: tuple[int, ...] = (3, 4, 5, 10),
                variables_per_survey: int = 12) -> dict[int, dict[str, int]]:
    """Authoring cost of each design as the number of surveys grows.

    The bipartite graph needs one edge per variable, so adding a survey costs
    ``O(|U_new|)``. The pairwise design needs a table for every ordered pair, so it costs
    ``S(S-1)`` tables and a rule for every pair of variables that share a construct.
    """
    out: dict[int, dict[str, int]] = {}
    for s in surveys:
        out[s] = {
            "surveys": s,
            "pairwise_tables": s * (s - 1),
            "pairwise_rules": s * (s - 1) * variables_per_survey,
            "graph_edges": s * variables_per_survey,
        }
    return out
