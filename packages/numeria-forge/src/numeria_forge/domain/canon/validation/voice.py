"""A CanonValidator for Character Voice Canon (v0.61.0).

Two related but distinct concerns, both under one validator (same
"one type, one file" precedent `ArtworkValidator` sets for its own
type, plus one small addition specific to Voice):

1. `VoiceLine` orphan/slot checks -- exactly `ArtworkValidator`'s
   shape, field-for-field: every `VoiceLine` should have a matching
   `HAS_VOICE_LINE` relationship (Character -> VoiceLine) for graph
   traversal, `line_slot: true` (the audio counterpart to
   `portrait_slot`) should only ever be set on an `approved` record,
   and at most one approved `line_slot: true` record should exist per
   character.
2. Character `voice:` completeness -- a Character that has started
   authoring a `voice:` block but left `signature_line` empty has
   nothing for the Hero's "Hear" control to fall back to when no
   audio exists yet (see `characterProfile.ts`'s
   `readVoiceProfile`/`resolvePrimaryVoiceLine` on the Studio side) --
   worth flagging even though nothing *requires* a Character to have
   a `voice:` block at all.

All WARNING, not ERROR, for the same reason every other brand-new-type
validator in this codebase is opt-in and non-blocking
(`ArtworkValidator`, `IllustrationValidator`,
`ProductionPlanningValidator`): today only Detective Derivative has
any Voice Canon content at all, so treating a gap as build-blocking
would fail `forge compile` against the real Foundation immediately.
Opt-in (`default_enabled=False`) in `CanonValidatorRegistry`, to be
promoted once Voice content covers more than a handful of characters --
the same promotion path every other brand-new type here was given.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.voice.orphaned"
LINE_APPROVAL_CODE = "canon.voice.unapproved-line-slot"
LINE_AMBIGUOUS_CODE = "canon.voice.ambiguous-line-slot"
INCOMPLETE_VOICE_BLOCK_CODE = "canon.voice.incomplete-voice-block"


class VoiceValidator(CanonValidator):
    """Flag VoiceLine entities missing their Character graph edge,
    line-slot records that aren't approved, characters with more than
    one approved line-slot record, and Characters whose `voice:` block
    is missing `signature_line`."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        parented_ids = {
            relationship.get("target", {}).get("id")
            for relationship in canon.by_type("HAS_VOICE_LINE")
        }

        approved_lines_by_character: dict[str, list[str]] = {}

        for voice_line in canon.by_type("VoiceLine"):
            if voice_line.id not in parented_ids:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"VoiceLine '{voice_line.id}' has no "
                            "HAS_VOICE_LINE relationship -- it won't be "
                            "reachable by walking the graph from its "
                            "Character, even though its `character` "
                            "field points at one."
                        ),
                        location=voice_line.source_path,
                    )
                )

            line_slot = bool(voice_line.data.get("line_slot", False))
            approval_status = voice_line.data.get("approval_status")

            if line_slot and approval_status != "approved":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=LINE_APPROVAL_CODE,
                        message=(
                            f"VoiceLine '{voice_line.id}' has "
                            "`line_slot: true` but `approval_status: "
                            f"{approval_status!r}` -- a character's live "
                            "voice line should be approved, not draft."
                        ),
                        location=voice_line.source_path,
                    )
                )
            elif line_slot and approval_status == "approved":
                character_id = voice_line.data.get("character", {}).get("id")
                if character_id:
                    approved_lines_by_character.setdefault(
                        character_id, []
                    ).append(voice_line.id)

        for character_id, line_ids in approved_lines_by_character.items():
            if len(line_ids) > 1:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=LINE_AMBIGUOUS_CODE,
                        message=(
                            f"Character '{character_id}' has "
                            f"{len(line_ids)} approved `line_slot: true` "
                            f"VoiceLine records ({', '.join(sorted(line_ids))}) "
                            "-- exactly one should be the live voice line."
                        ),
                        location=None,
                    )
                )

        for character in canon.by_type("Character"):
            voice_block = character.data.get("voice")

            if not voice_block:
                continue

            if not isinstance(voice_block, dict) or not str(
                voice_block.get("signature_line") or ""
            ).strip():
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INCOMPLETE_VOICE_BLOCK_CODE,
                        message=(
                            f"Character '{character.id}' has a `voice:` "
                            "block but no `signature_line` -- the Hero's "
                            "\"Hear\" control has nothing to fall back to "
                            "as text when no approved VoiceLine audio "
                            "exists."
                        ),
                        location=character.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
