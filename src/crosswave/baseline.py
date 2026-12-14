"""The comparison alternative: linear keyword scan over labels (no index, no graph)."""
from __future__ import annotations

from typing import Iterable

from .index import tokenize
from .models import Variable


def flat_search(variables: Iterable[Variable], query: str) -> set[str]:
    """Same tokenizer and AND semantics as InvertedIndex, but O(N*L) per query."""
    q = set(tokenize(query))
    if not q:
        return set()
    return {v.var_id for v in variables if q <= set(tokenize(f"{v.name} {v.label}"))}
