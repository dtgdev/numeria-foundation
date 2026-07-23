"""Grade bands (v0.22.0 -- "Curriculum Compiler, scoped core").

`knowledge/curriculum/grade-bands.yaml` has existed in the real Canon
since before this package was written -- six named bands (Early,
Explorer, Adventurer, Investigator, Scholar, Master) with age ranges --
but no Forge code has ever read it (confirmed by grep across `src/`
before this module existed). This is that wiring: the first real
consumer of `knowledge/curriculum/`.

Deliberately not folded into `domain.canon` -- grade bands are
curriculum-planning metadata, not a Canon entity type, and don't
participate in the entity/relationship graph the way `Concept`/
`Lesson`/etc. do. A plain YAML-backed catalog, read the same way
`RelationshipOntology` reads `ontology/relationship-types.yaml` (see
`numeria_forge.semantics.ontology`) -- structurally the closest
existing precedent.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


class GradeBandCatalogError(ValueError):
    """Raised when `curriculum/grade-bands.yaml` is missing or malformed."""


@dataclass(frozen=True, slots=True)
class GradeBand:
    """One named grade band, e.g. `GradeBand("Early", "5-7")`."""

    name: str
    ages: str


@dataclass(frozen=True, slots=True)
class GradeBandCatalog:
    """Every grade band declared in `curriculum/grade-bands.yaml`, in
    file order (the order the curriculum's author chose to list them
    in -- youngest to oldest in every real file seen so far, but nothing
    here assumes that; order is preserved, not sorted or inferred)."""

    bands: tuple[GradeBand, ...]

    def names(self) -> tuple[str, ...]:
        return tuple(band.name for band in self.bands)

    def contains(self, name: str) -> bool:
        return any(band.name == name for band in self.bands)

    def get(self, name: str) -> GradeBand | None:
        return next((band for band in self.bands if band.name == name), None)


def load_grade_bands(knowledge_root: Path) -> GradeBandCatalog:
    """Load `<knowledge_root>/curriculum/grade-bands.yaml`.

    Raises `GradeBandCatalogError` if the file is missing, unreadable,
    not valid YAML, or doesn't have the expected `grade_bands: {name:
    {ages: ...}}` shape -- callers (`CurriculumPlanner`) turn this into
    an ERROR diagnostic rather than letting it propagate as a raw
    exception, consistent with every other Canon-adjacent loader in
    this codebase (`RelationshipOntology.load`, `CanonLoader`).
    """

    path = knowledge_root / "curriculum" / "grade-bands.yaml"

    if not path.is_file():
        raise GradeBandCatalogError(f"grade band catalog not found at {path}")

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise GradeBandCatalogError(f"invalid YAML in {path}: {exc}") from exc

    if not isinstance(raw, dict) or not isinstance(raw.get("grade_bands"), dict):
        raise GradeBandCatalogError(
            f"{path} must contain a top-level 'grade_bands' mapping"
        )

    bands = tuple(
        GradeBand(name=name, ages=str((entry or {}).get("ages", "")))
        for name, entry in raw["grade_bands"].items()
    )

    return GradeBandCatalog(bands=bands)
