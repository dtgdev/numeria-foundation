"""A CanonValidator for the v0.64.0 ("Voice Generation Pipeline")
production step: checks the *state* of generated `VoiceTake` records,
as distinct from `VoiceValidator` above, which checks `VoiceLine`
orphan/slot/completeness. Every check here is specifically about the
generate -> review -> approve -> publish workflow itself:

1. At most one `published: true` take per VoiceLine -- `publish_take()`
   in `numeria_forge.voice.pipeline` already enforces this at write
   time (auto-unpublishing siblings), so this check exists to catch
   the record ever being hand-edited (or a future pipeline bug) into
   an inconsistent state, the same "the pipeline enforces it, the
   validator double-checks it" relationship `ArtworkValidator`/
   `VoiceValidator` have with their own slot fields.
2. A published take's `approval_status` is `approved` -- mirrors check 1's
   reasoning: `publish_take()` hard-gates on this already, so a
   violation here means the record was mutated outside the pipeline.
3. A published or approved take's audio file actually exists on disk,
   resolved relative to the take's own entity directory (`source_path.parent`)
   -- catches a take whose `entity.yaml` survived but whose `audio.wav`
   was deleted, moved, or never committed.
4. A published take's `validation.passed` is `true` -- `publish_take()`
   doesn't re-check this directly (it only requires `approval_status
   == approved`, and `approve_take()` is what hard-gates on
   `validation.passed`), so this check is the one place that would
   catch a published take whose recorded validation disagrees with
   its approval, e.g. a hand-edited record.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- the same
reasoning every other brand-new-type validator in this codebase
follows (`ArtworkValidator`, `VoiceValidator`,
`ProductionPlanningValidator`): today only a handful of proof-of-concept
takes exist, and the pipeline's own hard gates already prevent most of
these states from occurring through normal use, so nothing here should
be build-blocking for the real Foundation yet.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.voice-generation.ambiguous-published-take"
UNAPPROVED_PUBLISHED_CODE = "canon.voice-generation.unapproved-published-take"
MISSING_AUDIO_FILE_CODE = "canon.voice-generation.missing-audio-file"
FAILED_VALIDATION_PUBLISHED_CODE = "canon.voice-generation.failed-validation-published"


class VoiceGenerationValidator(CanonValidator):
    """Flag inconsistent VoiceTake production state: more than one
    published take per VoiceLine, a published take that isn't
    approved, a published/approved take whose audio file is missing
    on disk, and a published take whose recorded validation didn't
    actually pass."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        published_takes_by_line: dict[str, list[str]] = {}

        for take in canon.by_type("VoiceTake"):
            approval_status = take.data.get("approval_status")
            published = bool(take.data.get("published", False))
            audio = take.data.get("audio") or {}
            validation = take.data.get("validation") or {}
            voice_line_id = (take.data.get("voice_line") or {}).get("id")

            if published:
                if voice_line_id:
                    published_takes_by_line.setdefault(
                        voice_line_id, []
                    ).append(take.id)

                if approval_status != "approved":
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=UNAPPROVED_PUBLISHED_CODE,
                            message=(
                                f"VoiceTake '{take.id}' has `published: "
                                f"true` but `approval_status: "
                                f"{approval_status!r}` -- a published "
                                "take should always be approved first."
                            ),
                            location=take.source_path,
                        )
                    )

                if not validation.get("passed"):
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=FAILED_VALIDATION_PUBLISHED_CODE,
                            message=(
                                f"VoiceTake '{take.id}' is published "
                                "but its recorded `validation.passed` is "
                                "not true -- a published take's audio "
                                "should have passed duration/format "
                                "validation."
                            ),
                            location=take.source_path,
                        )
                    )

            if published or approval_status == "approved":
                audio_relative_path = str(audio.get("path") or "").strip()

                if not audio_relative_path:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=MISSING_AUDIO_FILE_CODE,
                            message=(
                                f"VoiceTake '{take.id}' is "
                                f"{'published' if published else 'approved'} "
                                "but records no `audio.path`."
                            ),
                            location=take.source_path,
                        )
                    )
                else:
                    audio_file = take.source_path.parent / audio_relative_path

                    if not audio_file.is_file():
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=MISSING_AUDIO_FILE_CODE,
                                message=(
                                    f"VoiceTake '{take.id}' is "
                                    f"{'published' if published else 'approved'} "
                                    f"but its audio file "
                                    f"'{audio_relative_path}' does not "
                                    "exist on disk."
                                ),
                                location=take.source_path,
                            )
                        )

        for voice_line_id, take_ids in published_takes_by_line.items():
            if len(take_ids) > 1:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"VoiceLine '{voice_line_id}' has "
                            f"{len(take_ids)} published VoiceTake "
                            f"records ({', '.join(sorted(take_ids))}) -- "
                            "exactly one take should be published as "
                            "the line's live audio."
                        ),
                        location=None,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
