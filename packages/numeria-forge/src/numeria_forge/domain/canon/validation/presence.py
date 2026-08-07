"""CharacterPresenceValidator (v4.33.0 -- "Character Presence & Living
Universe").

Deterministic checks that every published (CANON) Character carries
the governed Presence profile the Living Universe surfaces resolve
from: a ``presence`` block with ``greeting``, ``signature_phrase``,
``motto`` and ``core_belief``, plus the pre-existing ``voice`` block
(the narrative-voice half of the model, governed since the Character
Voice epic). Presence is authored Canon, never generated -- this
validator only ever names a missing field, never judges its writing.

All WARNING, opt-in (``default_enabled=False``); like
canon.story-discovery it ships green (all 19 voiced heroes authored
in this release) and exists to keep the bar as new heroes join.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

MISSING_PRESENCE_CODE = "presence.missing-presence-block"
MISSING_GREETING_CODE = "presence.missing-greeting"
MISSING_PHRASE_CODE = "presence.missing-signature-phrase"
MISSING_MOTTO_CODE = "presence.missing-motto"
MISSING_BELIEF_CODE = "presence.missing-core-belief"
MISSING_VOICE_CODE = "presence.missing-voice-block"


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


class CharacterPresenceValidator(CanonValidator):
    """Flag published Characters missing the governed Presence
    profile (presence block fields + the voice block)."""

    @property
    def name(self) -> str:
        return "canon.character-presence"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        characters = [
            entity
            for entity in canon.by_type("Character")
            if entity.data.get("status") == "CANON"
        ]

        for character in sorted(characters, key=lambda entity: entity.id):
            data = character.data
            where = character.source_path

            presence = data.get("presence")
            if not isinstance(presence, dict) or not presence:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_PRESENCE_CODE,
                        message=(
                            f"Character '{character.id}' has no presence "
                            "block (greeting, signature_phrase, motto, "
                            "core_belief)."
                        ),
                        location=where,
                    )
                )
            else:
                for field, code in (
                    ("greeting", MISSING_GREETING_CODE),
                    ("signature_phrase", MISSING_PHRASE_CODE),
                    ("motto", MISSING_MOTTO_CODE),
                    ("core_belief", MISSING_BELIEF_CODE),
                ):
                    if not _text(presence.get(field)):
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=code,
                                message=(
                                    f"Character '{character.id}' presence "
                                    f"block is missing {field}."
                                ),
                                location=where,
                            )
                        )

            voice = data.get("voice")
            if not isinstance(voice, dict) or not _text(
                voice.get("signature_line")
            ):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_VOICE_CODE,
                        message=(
                            f"Character '{character.id}' has no voice block "
                            "with a signature_line -- the narrative-voice "
                            "half of the Presence model."
                        ),
                        location=where,
                    )
                )

        return ValidationResult(
            validator=self.name, diagnostics=tuple(diagnostics)
        )
