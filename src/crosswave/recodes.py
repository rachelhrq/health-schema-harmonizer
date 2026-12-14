"""Hand-verified value recode maps between a GSS variable and a PSID variable."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

MISSING = "missing"


@dataclass(frozen=True)
class RecodeMap:
    """Maps every GSS source code to exactly one PSID target code, or "missing".

    Invariants: citation is non-empty; every source code in the source variable's
    value labels appears as a key (checked by `validate_against`), and each maps to
    one string target code or "missing". Maps may be lossy (many-to-one); `notes`
    says where.
    """

    concept_id: str
    source_var: str
    target_var: str
    mapping: dict[str, str]
    citation: str
    notes: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        if not self.citation.strip():
            raise ValueError("every RecodeMap needs a citation")
        if not self.mapping:
            raise ValueError("empty mapping")
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in self.mapping.items()):
            raise ValueError("codes must be strings")

    def validate_against(self, value_labels: dict[str, str]) -> None:
        """Raise ValueError unless mapping keys are exactly the source variable's coded values."""
        src, keys = set(value_labels), set(self.mapping)
        if src - keys:
            raise ValueError(f"{self.source_var}: unmapped source codes {sorted(src - keys)}")
        if keys - src:
            raise ValueError(f"{self.source_var}: mapping has unknown codes {sorted(keys - src)}")

    def apply(self, code: str) -> str:
        return self.mapping[str(code)]


def load_recodes(path: Path, catalog=None) -> list[RecodeMap]:
    """Load recodes.yaml; if a catalog is given, validate each map against GSS value labels."""
    maps = []
    for r in yaml.safe_load(Path(path).read_text()) or []:
        m = RecodeMap(r["concept_id"], r["source_var"], r["target_var"],
                      {str(k): str(v) for k, v in r["mapping"].items()},
                      r.get("citation", ""), r.get("notes", ""))
        if catalog is not None:
            m.validate_against(catalog.value_labels[m.source_var])
        maps.append(m)
    return maps
