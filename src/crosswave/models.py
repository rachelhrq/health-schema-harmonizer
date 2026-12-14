"""Domain models: Coverage, Variable, Concept, Break, and verdict ordering."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator

VERDICT_ORDER = ("safe", "unverified", "caution", "unsafe")
DATASETS = ("GSS", "PSID")
SEVERITIES = ("caution", "unsafe")


def worst(*verdicts: str) -> str:
    """Return the most severe verdict in VERDICT_ORDER; unknown values raise ValueError."""
    if not verdicts:
        raise ValueError("worst() needs at least one verdict")
    return max(verdicts, key=VERDICT_ORDER.index)


class Coverage:
    """An immutable set of survey years.

    Invariants: stores a frozenset of ints; iteration is ascending; never mutated
    after construction, so instances are safe to share and hash.
    """

    __slots__ = ("_years",)

    def __init__(self, years: Iterable[int] = ()):
        self._years = frozenset(int(y) for y in years)

    def __and__(self, other: "Coverage") -> "Coverage":
        return Coverage(self._years & other._years)

    def __or__(self, other: "Coverage") -> "Coverage":
        return Coverage(self._years | other._years)

    def __contains__(self, year: int) -> bool:
        return year in self._years

    def __len__(self) -> int:
        return len(self._years)

    def __iter__(self) -> Iterator[int]:
        return iter(sorted(self._years))

    def __bool__(self) -> bool:
        return bool(self._years)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Coverage) and self._years == other._years

    def __hash__(self) -> int:
        return hash(self._years)

    def __repr__(self) -> str:
        s = self.span()
        return "Coverage()" if s is None else f"Coverage({s[0]}..{s[1]}, n={len(self)})"

    @property
    def years(self) -> list[int]:
        return sorted(self._years)

    def span(self) -> tuple[int, int] | None:
        """(first, last) year, or None when empty."""
        return (min(self._years), max(self._years)) if self._years else None

    def split_at(self, break_years: Iterable[int]) -> list["Coverage"]:
        """Split into contiguous segments; a break at Y starts a new segment at the first year >= Y."""
        cuts = sorted(set(break_years))
        segments: list[list[int]] = []
        for y in self.years:
            idx = sum(1 for c in cuts if c <= y)  # number of breaks at or before y
            while len(segments) <= idx:
                segments.append([])
            segments[idx].append(y)
        return [Coverage(s) for s in segments if s]


@dataclass(frozen=True)
class Variable:
    """One survey variable in one dataset.

    Invariants: var_id == f"{dataset}:{name}"; dataset is GSS or PSID; equality and
    hashing use var_id only (coverage/label are descriptive).
    """

    var_id: str
    dataset: str
    name: str
    label: str
    coverage: Coverage
    series_id: str | None = None

    def __post_init__(self) -> None:
        if self.dataset not in DATASETS:
            raise ValueError(f"unknown dataset {self.dataset!r}")
        if self.var_id != f"{self.dataset}:{self.name}":
            raise ValueError(f"var_id {self.var_id!r} != '{self.dataset}:{self.name}'")

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Variable) and self.var_id == other.var_id

    def __hash__(self) -> int:
        return hash(self.var_id)


@dataclass(frozen=True)
class Concept:
    """A curated measurement concept with synonym phrases (both eras' wording)."""

    concept_id: str
    label: str
    synonyms: tuple[str, ...]


@dataclass(frozen=True)
class Break:
    """A documented methodological discontinuity starting at `year`.

    Invariants: severity in {caution, unsafe}; citation non-empty; empty applies_to
    means the whole dataset, otherwise only the named variables.
    """

    dataset: str
    year: int
    kind: str
    severity: str
    description: str
    citation: str
    applies_to: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"bad severity {self.severity!r}")
        if self.dataset not in DATASETS:
            raise ValueError(f"unknown dataset {self.dataset!r}")
        if not self.citation.strip():
            raise ValueError("every Break needs a citation")

    def affects(self, cov: Coverage) -> bool:
        """True iff the range crosses the break: min(cov) < year <= max(cov)."""
        s = cov.span()
        return s is not None and s[0] < self.year <= s[1]
