"""HeroIdentityValidator (v4.39.0 -- "Hero Identity Studio").

Deterministic checks that every published (CANON) Character carries
the governed identity the creative pipeline builds on: a title, a
role, an age_range within the governed vocabulary, a REPRESENTED_BY
concept, and a home (a Location naming them as guardian or resident).
Identity is authored once, in one place -- this validator only ever
names a missing or out-of-vocabulary field, never guesses a value
(missing age ranges stay missing until a human authors them).

All WARNING, opt-in (``default_enabled=False``). Unlike the other
creative validators this one does NOT ship green: age_range is a new
governed field and no hero has one yet -- the findings are the honest
authoring backlog, exactly as the PRD's migration rule requires
("no guessed values").
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

MISSING_TITLE_CODE = "hero-identity.missing-title"
MISSING_ROLE_CODE = "hero-identity.missing-role"
MISSING_AGE_CODE = "hero-identity.missing-age-range"
INVALID_AGE_CODE = "hero-identity.invalid-age-range"
MISSING_CONCEPT_CODE = "hero-identity.missing-concept"
MISSING_HOME_CODE = "hero-identity.missing-home"

# Mirror of the governed vocabulary served by the Studio backend
# (hero_identity_service.AGE_RANGES) -- same convention as
# STORY_MOODS.
AGE_RANGES = (
    "Toddler (2–4)",
    "Young Child (5–7)",
    "Child (8–10)",
    "Preteen (11–12)",
    "Teen (13–17)",
    "Young Adult",
    "Adult",
    "Senior",
)


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


class HeroIdentityValidator(CanonValidator):
    """Flag published Characters missing governed identity fields."""

    @property
    def name(self) -> str:
        return "canon.hero-identity"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        # Concept linkage: REPRESENTED_BY (Concept -> Character).
        represented_targets = set()
        for entity in canon.entities.values():
            if entity.type != "REPRESENTED_BY":
                continue
            target = entity.data.get("target")
            if isinstance(target, dict):
                target_id = target.get("id")
                if isinstance(target_id, str):
                    represented_targets.add(target_id)

        # Home: any Location naming the hero as guardian/resident.
        homed = set()
        for entity in canon.by_type("Location"):
            guardian = _text(entity.data.get("guardian"))
            if guardian:
                homed.add(guardian)
            residents = entity.data.get("primary_resident")
            if isinstance(residents, list):
                homed.update(
                    r for r in residents if isinstance(r, str)
                )

        characters = [
            entity
            for entity in canon.by_type("Character")
            if entity.data.get("status") == "CANON"
        ]

        for character in sorted(characters, key=lambda e: e.id):
            data = character.data
            where = character.source_path

            def warn(code: str, message: str) -> None:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=code,
                        message=message,
                        location=where,
                    )
                )

            if not _text(data.get("title")):
                warn(
                    MISSING_TITLE_CODE,
                    f"Character '{character.id}' has no title.",
                )
            if not _text(data.get("role")):
                warn(
                    MISSING_ROLE_CODE,
                    f"Character '{character.id}' has no role.",
                )

            age = data.get("age_range")
            if not _text(age):
                warn(
                    MISSING_AGE_CODE,
                    f"Character '{character.id}' has no governed "
                    "age_range -- author it in the Hero Identity "
                    "Studio (never guessed).",
                )
            elif age not in AGE_RANGES:
                warn(
                    INVALID_AGE_CODE,
                    f"Character '{character.id}' age_range '{age}' "
                    f"is not in the governed vocabulary "
                    f"{list(AGE_RANGES)}.",
                )

            if character.id not in represented_targets:
                warn(
                    MISSING_CONCEPT_CODE,
                    f"Character '{character.id}' has no "
                    "REPRESENTED_BY concept -- the identity model's "
                    "'Primary Mathematical Concept' resolves through "
                    "that edge.",
                )

            if character.id not in homed:
                warn(
                    MISSING_HOME_CODE,
                    f"Character '{character.id}' has no home -- no "
                    "Location names them as guardian or "
                    "primary_resident.",
                )

        return ValidationResult(
            validator=self.name, diagnostics=tuple(diagnostics)
        )
