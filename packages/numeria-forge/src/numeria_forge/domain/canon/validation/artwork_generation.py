"""A CanonValidator for the v0.67.0 ("Artwork Generation Pipeline")
production step: checks the *state* of generated `ArtworkTake`
records, as distinct from `ArtworkValidator` above, which checks
`Artwork` orphan/slot/completeness. Mirrors `VoiceGenerationValidator`
(`voice_generation.py`) check-for-check -- both packages validate the
same generate -> review -> approve -> publish workflow shape for two
different media types:

1. At most one `published: true` take per Artwork slot -- `publish_take()`
   in `numeria_forge.artwork.pipeline` already enforces this at write
   time (auto-unpublishing siblings), so this check exists to catch
   the record ever being hand-edited (or a future pipeline bug) into
   an inconsistent state.
2. A published take's `approval_status` is `approved` -- mirrors check 1's
   reasoning: `publish_take()` hard-gates on this already, so a
   violation here means the record was mutated outside the pipeline.
3. A published or approved take's image file actually exists on disk,
   resolved relative to the take's own entity directory
   (`source_path.parent`) -- catches a take whose `entity.yaml`
   survived but whose `image.png` was deleted, moved, or never
   committed.
4. A published take's `validation.passed` is `true` -- `publish_take()`
   doesn't re-check this directly (it only requires `approval_status
   == approved`, and `approve_take()` is what hard-gates on
   `validation.passed`), so this check is the one place that would
   catch a published take whose recorded validation disagrees with
   its approval, e.g. a hand-edited record.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- the same
reasoning every other brand-new-type validator in this codebase
follows (`ArtworkValidator`, `VoiceValidator`, `VoiceGenerationValidator`,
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

DIAGNOSTIC_CODE = "canon.artwork-generation.ambiguous-published-take"
UNAPPROVED_PUBLISHED_CODE = "canon.artwork-generation.unapproved-published-take"
MISSING_IMAGE_FILE_CODE = "canon.artwork-generation.missing-image-file"
FAILED_VALIDATION_PUBLISHED_CODE = "canon.artwork-generation.failed-validation-published"


class ArtworkGenerationValidator(CanonValidator):
    """Flag inconsistent ArtworkTake production state: more than one
    published take per Artwork slot, a published take that isn't
    approved, a published/approved take whose image file is missing
    on disk, and a published take whose recorded validation didn't
    actually pass."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        published_takes_by_artwork: dict[str, list[str]] = {}

        for take in canon.by_type("ArtworkTake"):
            approval_status = take.data.get("approval_status")
            published = bool(take.data.get("published", False))
            image = take.data.get("image") or {}
            validation = take.data.get("validation") or {}
            artwork_id = (take.data.get("artwork") or {}).get("id")

            if published:
                if artwork_id:
                    published_takes_by_artwork.setdefault(
                        artwork_id, []
                    ).append(take.id)

                if approval_status != "approved":
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=UNAPPROVED_PUBLISHED_CODE,
                            message=(
                                f"ArtworkTake '{take.id}' has `published: "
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
                                f"ArtworkTake '{take.id}' is published "
                                "but its recorded `validation.passed` is "
                                "not true -- a published take's image "
                                "should have passed dimension/format/"
                                "integrity validation."
                            ),
                            location=take.source_path,
                        )
                    )

            if published or approval_status == "approved":
                image_relative_path = str(image.get("path") or "").strip()

                if not image_relative_path:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=MISSING_IMAGE_FILE_CODE,
                            message=(
                                f"ArtworkTake '{take.id}' is "
                                f"{'published' if published else 'approved'} "
                                "but records no `image.path`."
                            ),
                            location=take.source_path,
                        )
                    )
                else:
                    image_file = take.source_path.parent / image_relative_path

                    if not image_file.is_file():
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=MISSING_IMAGE_FILE_CODE,
                                message=(
                                    f"ArtworkTake '{take.id}' is "
                                    f"{'published' if published else 'approved'} "
                                    f"but its image file "
                                    f"'{image_relative_path}' does not "
                                    "exist on disk."
                                ),
                                location=take.source_path,
                            )
                        )

        for artwork_id, take_ids in published_takes_by_artwork.items():
            if len(take_ids) > 1:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Artwork '{artwork_id}' has "
                            f"{len(take_ids)} published ArtworkTake "
                            f"records ({', '.join(sorted(take_ids))}) -- "
                            "exactly one take should be published as "
                            "the slot's live image."
                        ),
                        location=None,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
