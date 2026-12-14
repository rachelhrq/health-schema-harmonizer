"""Study-level metadata: one record per survey and wave.

Variable-level lineage says *which* item became which. Study-level metadata says what kind of
survey each wave was (frame, unit, mode, weight), so a series can explain why two waves are
not fully comparable even when a variable keeps its name.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .models import SURVEYS, WAVES, SchemaValidationError

DEFAULT_STUDIES = Path(__file__).resolve().parents[2] / "metadata" / "study_metadata.json"


@dataclass(frozen=True)
class StudyMeta:
    """One survey wave.

    Invariants:
        * ``survey`` is one of :data:`~harmonizer.models.SURVEYS` and ``wave`` one of
          :data:`~harmonizer.models.WAVES`.
        * ``citation`` names the document the facts were taken from; a record without one is
          rejected at load time.
    """

    survey: str
    wave: int
    sampling_frame: str
    unit_of_analysis: str
    mode: str
    weight_variable: str
    comparability_notes: str
    citation: str


def load_studies(path: Path = DEFAULT_STUDIES) -> dict[tuple[str, int], StudyMeta]:
    """Read ``study_metadata.json`` into ``{(survey, wave): StudyMeta}``."""
    out: dict[tuple[str, int], StudyMeta] = {}
    for row in json.loads(Path(path).read_text())["studies"]:
        if row["survey"] not in SURVEYS or int(row["wave"]) not in WAVES:
            raise SchemaValidationError(
                f"study row {row.get('survey')} {row.get('wave')} is not a known survey/wave")
        if not str(row.get("citation", "")).strip():
            raise SchemaValidationError(
                f"study row {row['survey']} {row['wave']} has no citation")
        out[(row["survey"], int(row["wave"]))] = StudyMeta(
            row["survey"], int(row["wave"]), row.get("sampling_frame", ""),
            row.get("unit_of_analysis", "person"), row.get("mode", ""),
            row.get("weight_variable", ""), row.get("comparability_notes", ""),
            row["citation"])
    return out
