"""Domain model for cross-survey schema alignment.

Three node/edge types carry the whole contract:

* :class:`SurveyVariable` - a concrete variable in one survey (partition U).
* :class:`HealthConstruct` - a canonical concept the surveys try to measure (partition V).
* :class:`AlignmentEdge` - a weighted, directed U->V claim that some source variables of a
  single survey measure a construct, together with the deterministic recode that maps raw
  survey codes into the construct's canonical domain.

Every invariant below is enforced at construction time, so an object that exists is valid.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Mapping

SURVEYS = ("PSID", "BRFSS", "MEPS", "NHIS")
#: survey years covered; microdata exists only for BASE_WAVE, earlier waves are metadata only
WAVES = (2017, 2019, 2021, 2023)
BASE_WAVE = 2023
#: a lineage link weaker than this is reported as a break in a variable's series
BREAK_THRESHOLD = 0.8
DATA_TYPES = ("binary", "ordinal", "continuous")


class SchemaValidationError(ValueError):
    """Raised when metadata or microdata violates the declared schema contract."""


class BipartiteViolationError(ValueError):
    """Raised when an edge would connect two nodes of the same partition."""


class UnknownNodeError(KeyError):
    """Raised when a uid is not registered in the graph.

    Subclasses ``KeyError`` so ordinary lookup handling still works, while carrying a message
    that names the missing uid instead of repeating it bare.
    """

    def __init__(self, uid: str, hint: str = "") -> None:
        self.uid = uid
        super().__init__(f"{uid!r} is not in the graph{(': ' + hint) if hint else ''}")

    def __str__(self) -> str:
        return self.args[0]


@dataclass(frozen=True)
class SurveyVariable:
    """One variable in one survey.

    Invariants:
        * ``survey`` is one of :data:`SURVEYS`.
        * ``code`` is non-blank; ``uid`` (``"SURVEY:CODE"``) is globally unique in a graph.
        * ``wave`` is one of :data:`WAVES`. ``uid`` is ``"SURVEY:CODE"`` for the base wave and
          ``"SURVEY:CODE@WAVE"`` otherwise, so the same code in two waves is two nodes while
          every v2 uid is unchanged.
        * Equality and hashing are by ``uid`` alone, so metadata differences never split a node.
        * ``sentinels`` holds this variable's own missing codes; it is never a survey-wide set,
          because the same integer can be a sentinel for one variable and a real response for
          another (BRFSS ``9`` is "refused" for DIABETE4 but a valid band for _AGEG5YR).
    """

    survey: str
    code: str
    label: str
    question_text: str = ""
    value_labels: Mapping[int, str] = field(default_factory=dict)
    sentinels: frozenset = frozenset()
    unit_of_analysis: str = "person"
    wave: int = BASE_WAVE

    def __post_init__(self) -> None:
        if self.wave not in WAVES:
            raise SchemaValidationError(
                f"unknown wave {self.wave!r}; expected one of {WAVES}")
        if self.survey not in SURVEYS:
            raise SchemaValidationError(
                f"unknown survey {self.survey!r}; expected one of {SURVEYS}")
        if not self.code or not self.code.strip():
            raise SchemaValidationError("variable code must be non-blank")
        object.__setattr__(self, "code", self.code.strip())
        object.__setattr__(self, "sentinels", frozenset(self.sentinels))

    @property
    def uid(self) -> str:
        base = f"{self.survey}:{self.code}"
        return base if self.wave == BASE_WAVE else f"{base}@{self.wave}"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SurveyVariable) and other.uid == self.uid

    def __hash__(self) -> int:
        return hash(self.uid)

    def __repr__(self) -> str:
        return f"SurveyVariable({self.uid!r})"


@dataclass(frozen=True)
class HealthConstruct:
    """A canonical health concept that several surveys measure differently.

    Invariants:
        * ``data_type`` is one of :data:`DATA_TYPES`.
        * An ordinal construct declares ``ordinal_range`` as ``(low, high)`` with low < high.
        * :meth:`validate` is the single definition of the canonical domain; every recode
          output in the system is checked against it.
    """

    construct_id: str
    domain: str
    data_type: Literal["binary", "ordinal", "continuous"]
    description: str
    ordinal_range: tuple[int, int] | None = None
    unit_of_analysis: str = "person"

    def __post_init__(self) -> None:
        if self.data_type not in DATA_TYPES:
            raise SchemaValidationError(
                f"unknown data_type {self.data_type!r}; expected one of {DATA_TYPES}")
        if self.data_type == "ordinal":
            r = self.ordinal_range
            if not (isinstance(r, tuple) and len(r) == 2 and r[0] < r[1]):
                raise SchemaValidationError(
                    f"ordinal construct {self.construct_id!r} needs ordinal_range=(low, high)")

    def validate(self, value: Any) -> bool:
        """True when ``value`` lies in this construct's canonical domain (``None`` always does)."""
        if value is None:
            return True
        if self.data_type == "binary":
            return isinstance(value, bool)
        if self.data_type == "ordinal":
            if isinstance(value, bool) or not isinstance(value, int):
                return False
            low, high = self.ordinal_range  # type: ignore[misc]
            return low <= value <= high
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        return float(value) >= 0.0

    @property
    def uid(self) -> str:
        return self.construct_id

    def __repr__(self) -> str:
        return f"HealthConstruct({self.construct_id!r}, {self.data_type})"


@dataclass(frozen=True)
class AlignmentEdge:
    """A weighted claim that ``source_vars`` measure ``construct``.

    Invariants:
        * ``0.0 < confidence <= 1.0`` - a zero-confidence claim is an absent edge, not an edge.
        * ``source_vars`` is non-empty and every member belongs to the same survey, so
          :attr:`survey` is well defined and composite recodes never straddle two frames.
        * ``recode_fn`` maps a raw row (``{code: value}``) into ``construct``'s canonical
          domain or ``None``; callers assert this with ``construct.validate``.
    """

    source_vars: tuple[SurveyVariable, ...]
    construct: HealthConstruct
    confidence: float
    notes: str
    recode_fn: Callable[[dict[str, Any]], Any]
    kind: str = "exact"

    def __post_init__(self) -> None:
        if not self.source_vars:
            raise SchemaValidationError("an alignment edge needs at least one source variable")
        surveys = {v.survey for v in self.source_vars}
        if len(surveys) != 1:
            raise SchemaValidationError(
                f"source variables must share one survey, got {sorted(surveys)}")
        if not 0.0 < float(self.confidence) <= 1.0:
            raise SchemaValidationError(
                f"confidence must be in (0.0, 1.0], got {self.confidence}")

    @property
    def survey(self) -> str:
        return self.source_vars[0].survey

    @property
    def is_composite(self) -> bool:
        return len(self.source_vars) > 1

    def __repr__(self) -> str:
        codes = "+".join(v.code for v in self.source_vars)
        return f"AlignmentEdge({self.survey}:{codes} -> {self.construct.construct_id}, w={self.confidence})"


@dataclass(frozen=True)
class LineageEdge:
    """A claim that ``target`` is the later-wave successor of ``source`` in one survey.

    Invariants:
        * both variables belong to the same survey (cross-survey links go through constructs);
        * ``target.wave > source.wave``: lineage only points forward in time;
        * ``0.0 < confidence <= 1.0``;
        * ``reversible`` requires ``kind`` of ``"same"`` or ``"rename"``: search walks an edge
          backward only when the change is believed to lose no information. Value codes are
          not always diffed, so ``confidence`` below 1.0 records that uncertainty.
    """

    source: SurveyVariable
    target: SurveyVariable
    confidence: float
    notes: str
    citation: str
    reversible: bool = False
    kind: str = "same"

    def __post_init__(self) -> None:
        if self.source.survey != self.target.survey:
            raise SchemaValidationError(
                f"lineage must stay within one survey, got {self.source.survey} and "
                f"{self.target.survey}")
        if self.target.wave <= self.source.wave:
            raise SchemaValidationError(
                f"lineage must move forward in time, got {self.source.wave} -> "
                f"{self.target.wave}")
        if not 0.0 < float(self.confidence) <= 1.0:
            raise SchemaValidationError(
                f"confidence must be in (0.0, 1.0], got {self.confidence}")
        if self.reversible and self.kind not in ("same", "rename"):
            raise SchemaValidationError(
                f"a {self.kind!r} lineage edge changes the question and cannot be reversible")

    @property
    def is_break(self) -> bool:
        return self.confidence < BREAK_THRESHOLD


@dataclass(frozen=True)
class DerivationEdge:
    """A directed conversion between two constructs, e.g. exact age to a five-year band.

    Invariants:
        * ``source`` and ``target`` are different constructs;
        * ``0.0 < confidence <= 1.0`` is how much information survives the conversion;
        * ``transform`` maps a ``source`` canonical value to a ``target`` canonical value or
          ``None``; there is deliberately no reverse edge unless one is declared.
    """

    source: HealthConstruct
    target: HealthConstruct
    confidence: float
    notes: str
    transform: Callable[[Any], Any]

    def __post_init__(self) -> None:
        if self.source.construct_id == self.target.construct_id:
            raise SchemaValidationError("a derivation must connect two different constructs")
        if not 0.0 < float(self.confidence) <= 1.0:
            raise SchemaValidationError(
                f"confidence must be in (0.0, 1.0], got {self.confidence}")
