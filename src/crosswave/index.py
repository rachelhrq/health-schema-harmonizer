"""Token inverted index: normalized token -> set of variable ids."""
from __future__ import annotations

import re

STOPWORDS = frozenset({"the", "of", "a", "an", "to", "in", "for", "and", "or"})
_SPLIT = re.compile(r"[^a-z0-9]+")
_YEAR_SUFFIX = re.compile(r"\d\d")


def tokenize(text: str) -> list[str]:
    """Lowercase, split on non-alphanumerics, drop stopwords and 2-digit year suffixes."""
    return [t for t in _SPLIT.split(text.lower())
            if t and t not in STOPWORDS and not _YEAR_SUFFIX.fullmatch(t)]


class InvertedIndex:
    """Posting lists of variable ids per token.

    Invariant: search() is AND across query tokens and returns an empty set when
    the query has no usable tokens (never every variable).
    """

    def __init__(self) -> None:
        self._post: dict[str, set[str]] = {}

    def add(self, var_id: str, text: str) -> None:
        for t in set(tokenize(text)):
            self._post.setdefault(t, set()).add(var_id)

    def search(self, query: str) -> set[str]:
        toks = tokenize(query)
        if not toks:
            return set()
        sets = [self._post.get(t, set()) for t in toks]
        return set.intersection(*sorted(sets, key=len))
