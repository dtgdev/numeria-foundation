"""LivingPlaceValidator (v4.34.0 -- "The Living Mathematical World").

Deterministic checks that every published (CANON) Location carries the
governed Living Place identity the world surfaces resolve from: a
``story_hook``, an ``educational_meaning``, a ``landmark`` (name +
meaning), an ``atmosphere`` (mood within the shared STORY_MOODS
vocabulary), a ``history`` (founding + legend), a ``presence`` greeting,
a resident hero (``guardian`` or ``primary_resident``), and
``primary_concepts``. World knowledge belongs in Canon -- this
validator only ever names a missing field, never judges its writing.

All WARNING, opt-in (``default_enabled=False``); like
canon.character-presence it ships green (all 5 Locations authored in
this release) and exists to keep the bar as the world grows.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.discovery import STORY_MOODS
from numeria_forge.domain.canon.validation.result import ValidationResult

MISSING_HOOK_CODE = "world.missing-story-hook"
MISSING_MEANING_CODE = "world.missing-educational-meaning"
MISSING_LANDMARK_CODE = "world.missing-landmark"
MISSING_ATMOSPHERE_CODE = "world.missing-atmosphere"
INVALID_MOOD_CODE = "world.invalid-mood"
MISSING_HISTORY_CODE = "world.missing-history"
MISSING_GREETING_CODE = "world.missing-greeting"
MISSING_RESIDENT_CODE = "world.missing-resident"
MISSING_CONCEPTS_CODE = "world.missing-primary-concepts"


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


class LivingPlaceValidator(CanonValidator):
    """Flag published Locations missing the governed Living Place
    identity (hook, meaning, landmark, atmosphere, history, greeting,
    resident, concepts)."""

    @property
    def name(self) -> str:
        return "canon.living-place"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        locations = [
            entity
            for entity in canon.by_type("Location")
            if entity.data.get("status") == "CANON"
        ]

        for location in sorted(locations, key=lambda entity: entity.id):
            data = location.data
            where = location.source_path

            def warn(code: str, message: str) -> None:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=code,
                        message=message,
                        location=where,
                    )
                )

            if not _text(data.get("story_hook")):
                warn(
                    MISSING_HOOK_CODE,
                    f"Location '{location.id}' has no story_hook.",
                )

            if not _text(data.get("educational_meaning")):
                warn(
                    MISSING_MEANING_CODE,
                    f"Location '{location.id}' has no educational_meaning "
                    "-- every place in Numeria exists to teach something.",
                )

            landmark = data.get("landmark")
            if (
                not isinstance(landmark, dict)
                or not _text(landmark.get("name"))
                or not _text(landmark.get("meaning"))
            ):
                warn(
                    MISSING_LANDMARK_CODE,
                    f"Location '{location.id}' has no landmark with a name "
                    "and an educational meaning.",
                )

            atmosphere = data.get("atmosphere")
            if not isinstance(atmosphere, dict) or not isinstance(
                atmosphere.get("mood"), list
            ):
                warn(
                    MISSING_ATMOSPHERE_CODE,
                    f"Location '{location.id}' has no atmosphere block "
                    "with a mood list.",
                )
            else:
                for mood in atmosphere["mood"]:
                    if mood not in STORY_MOODS:
                        warn(
                            INVALID_MOOD_CODE,
                            f"Location '{location.id}' atmosphere mood "
                            f"'{mood}' is not in the shared story-mood "
                            f"vocabulary {STORY_MOODS}.",
                        )

            history = data.get("history")
            if (
                not isinstance(history, dict)
                or not _text(history.get("founding"))
                or not _text(history.get("legend"))
            ):
                warn(
                    MISSING_HISTORY_CODE,
                    f"Location '{location.id}' has no history block with "
                    "a founding and a legend.",
                )

            presence = data.get("presence")
            if not isinstance(presence, dict) or not _text(
                presence.get("greeting")
            ):
                warn(
                    MISSING_GREETING_CODE,
                    f"Location '{location.id}' has no presence greeting.",
                )

            residents = data.get("primary_resident")
            if not _text(data.get("guardian")) and not (
                isinstance(residents, list) and residents
            ):
                warn(
                    MISSING_RESIDENT_CODE,
                    f"Location '{location.id}' has no resident hero "
                    "(guardian or primary_resident).",
                )

            concepts = data.get("primary_concepts")
            if not (isinstance(concepts, list) and concepts):
                warn(
                    MISSING_CONCEPTS_CODE,
                    f"Location '{location.id}' has no primary_concepts.",
                )

        return ValidationResult(
            validator=self.name, diagnostics=tuple(diagnostics)
        )
