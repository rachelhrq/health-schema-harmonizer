"""Turn declarative recode specs from the mapping table into deterministic callables.

A recode takes a raw survey row (``{variable_code: value}``) and returns a value inside the
target construct's canonical domain, or ``None``. Every recode sanitises first: the variable's
own sentinel codes become ``None`` before anything else happens. Sentinels are per variable
because the same integer carries different meanings across variables in the same survey
(BRFSS ``9`` is "refused" for ``DIABETE4`` but a real 60-64 age band for ``_AGEG5YR``).

Spec kinds:
    ``ordinal``  pass the scale through unchanged after sanitising.
    ``map``      look the sanitised code up in an explicit code -> value table.
    ``or``       logical OR across several items; ``None`` only when all are missing.
    ``money``    non-negative float, else ``None``.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Iterable

from .models import SchemaValidationError


def sanitize(value: Any, sentinels: Iterable[float]) -> float | None:
    """Return ``value`` as a number, or ``None`` if it is missing or a declared sentinel."""
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(num):
        return None
    if num in {float(s) for s in sentinels}:
        return None
    return int(num) if num.is_integer() else num


def domain_guarded(fn: Callable[[dict[str, Any]], Any], construct) -> Callable[[dict[str, Any]], Any]:
    """Wrap a recode so a value outside the construct's canonical domain becomes ``None``.

    This makes the AlignmentEdge invariant structural rather than aspirational: however a
    recode spec is written, nothing that is not a legal value for the construct can reach a
    caller. An undocumented survey code therefore reads as missing, never as a real answer.
    """

    def guarded(row: dict[str, Any]) -> Any:
        out = fn(row)
        return out if construct.validate(out) else None

    guarded.__doc__ = f"Recode into {construct.construct_id} ({construct.data_type})."
    return guarded


def _sentinels_for(code: str, variables: dict[str, dict]) -> frozenset:
    meta = variables.get(code)
    return frozenset(meta.get("sentinels", ())) if meta else frozenset()


def make_recode(spec: dict, variables: dict[str, dict]) -> Callable[[dict[str, Any]], Any]:
    """Build the callable described by ``spec``.

    Args:
        spec: the ``recode`` object from one edge of the mapping table.
        variables: ``{code: variable metadata}`` for this edge's survey, used for sentinels.

    Raises:
        SchemaValidationError: the spec names an unsupported kind.
    """
    kind = spec.get("kind")

    if kind == "ordinal":
        code = spec["on"]
        sent = _sentinels_for(code, variables)

        def ordinal(row: dict[str, Any]) -> int | None:
            value = sanitize(row.get(code), sent)
            return int(value) if isinstance(value, (int, float)) and float(value).is_integer() else None
        return ordinal

    if kind == "map":
        code = spec["on"]
        sent = _sentinels_for(code, variables)
        table = {float(k): v for k, v in spec["map"].items()}

        def mapped(row: dict[str, Any]) -> Any:
            value = sanitize(row.get(code), sent)
            return None if value is None else table.get(float(value))
        return mapped

    if kind == "or":
        terms = []
        for term in spec["terms"]:
            code = term["on"]
            terms.append((code, _sentinels_for(code, variables),
                          {float(c) for c in term.get("true_codes", ())},
                          {float(c) for c in term.get("false_codes", ())}))

        def any_true(row: dict[str, Any]) -> bool | None:
            saw_false = False
            for code, sent, true_codes, false_codes in terms:
                value = sanitize(row.get(code), sent)
                if value is None:
                    continue
                if float(value) in true_codes:
                    return True
                if float(value) in false_codes:
                    saw_false = True
            return False if saw_false else None
        return any_true

    if kind == "money":
        code = spec["on"]
        sent = _sentinels_for(code, variables)

        def money(row: dict[str, Any]) -> float | None:
            value = sanitize(row.get(code), sent)
            if value is None or float(value) < 0:
                return None
            return float(value)
        return money

    raise SchemaValidationError(f"unsupported recode kind {kind!r}")


#: lower bound in years of each BRFSS five-year age band (code 14 is missing)
BRFSS_BAND_FLOOR = {1: 18, 2: 25, 3: 30, 4: 35, 5: 40, 6: 45, 7: 50, 8: 55,
                    9: 60, 10: 65, 11: 70, 12: 75, 13: 80}


def years_to_band5(years: Any) -> int | None:
    """Coarsen exact age in years to a BRFSS five-year band code (1-13), or ``None``.

    Under 18 or missing has no band. The reverse conversion does not exist: a band cannot
    recover exact age, which is why the derivation edge is directed.
    """
    try:
        age = float(years)
    except (TypeError, ValueError):
        return None
    if math.isnan(age) or age < BRFSS_BAND_FLOOR[1]:
        return None
    return max(code for code, floor in BRFSS_BAND_FLOOR.items() if floor <= age)


#: transforms a derivation edge in the mapping table may name
DERIVATIONS: dict[str, Callable[[Any], Any]] = {"years_to_band5": years_to_band5}
