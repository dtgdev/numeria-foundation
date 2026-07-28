"""A CanonValidator for `ArtworkQualityProfile` entities (v1.4.0 --
"Artwork Quality Gate Foundation"). Mirrors `CompositionBibleValidator`/
`StyleBibleValidator`'s own split: `resolve_artwork_quality_profile()`
only ever raises on a *structural* problem (entity missing, wrong
status, a required field completely absent or the wrong basic type)
because it must be usable mid-authoring; this validator instead flags
*semantic* governance problems in an otherwise-structurally-valid
record -- a non-positive minimum dimension, an empty or unrecognized
`allowed_formats` entry, more than one active default -- the same
"resolver enforces the floor, validator warns about quality" split
every prior Bible validator in this codebase follows.

One check is deliberately cross-entity rather than per-
`ArtworkQualityProfile` (`quality-profile.not-found`): it scans
`ArtworkTake` records for `quality.quality_profile_id` provenance
(recorded by `evaluate()`/`evaluate_artwork_take()` onto every take's
own `quality:` block), the same "real usage, computed from real Canon
data" discipline `CompositionBibleValidator`'s own cross-entity checks
already apply.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- same
reasoning every other brand-new-type validator in this codebase
follows: today only one proof-of-concept Quality Profile exists in the
real Foundation, and nothing here should be build-blocking yet.
"""

from __future__ import annotations

from numeria_forge.artwork.validation import SUPPORTED_FORMATS
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

MISSING_NAME_CODE = "quality-profile.missing-name"
INVALID_DEFAULT_CODE = "quality-profile.invalid-default"
MULTIPLE_DEFAULTS_CODE = "quality-profile.multiple-defaults"
INVALID_MINIMUM_DIMENSION_CODE = "quality-profile.invalid-minimum-dimension"
INVALID_ALLOWED_FORMATS_CODE = "quality-profile.invalid-allowed-formats"
INVALID_REQUIRE_FLAG_CODE = "quality-profile.invalid-require-flag"
NOT_FOUND_CODE = "quality-profile.not-found"

_REQUIRE_FLAG_FIELDS: tuple[str, ...] = (
    "require_style_bible",
    "require_appearance_bible",
    "require_composition_bible",
    "require_prompt_checksum",
    "require_output_checksum",
)


class ArtworkQualityProfileValidator(CanonValidator):
    """Flag semantic governance problems in `ArtworkQualityProfile`
    records and in the `ArtworkTake` records that reference one:
    missing name, invalid/ambiguous default configuration, a
    non-positive governed minimum dimension, an empty or unrecognized
    `allowed_formats` entry, a non-boolean `require_*` flag, and a
    dangling `quality_profile_id` reference."""

    @property
    def name(self) -> str:
        return "canon.quality-profile.governance"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        quality_profiles = canon.by_type("ArtworkQualityProfile")

        active_defaults = [
            candidate
            for candidate in quality_profiles
            if candidate.data.get("status") == "CANON"
            and candidate.data.get("is_default") is True
        ]

        for entity in quality_profiles:
            data = entity.data

            if not str(data.get("name") or "").strip():
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_NAME_CODE,
                        message=(
                            f"ArtworkQualityProfile '{entity.id}' has no "
                            "`name` -- every Quality Profile should be "
                            "named before it's relied on to gate real "
                            "artwork generation."
                        ),
                        location=entity.source_path,
                    )
                )

            is_default = data.get("is_default")
            if not isinstance(is_default, bool):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_DEFAULT_CODE,
                        message=(
                            f"ArtworkQualityProfile '{entity.id}' has "
                            f"`is_default: {is_default!r}`, which must be "
                            "`true` or `false`."
                        ),
                        location=entity.source_path,
                    )
                )
            elif is_default and data.get("status") != "CANON":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_DEFAULT_CODE,
                        message=(
                            f"ArtworkQualityProfile '{entity.id}' has "
                            "`is_default: true` but status "
                            f"{data.get('status')!r}, not 'CANON' -- only "
                            "an already-reviewed Quality Profile can be "
                            "the Foundation's active default."
                        ),
                        location=entity.source_path,
                    )
                )

            if len(active_defaults) > 1 and entity in active_defaults:
                other_ids = ", ".join(
                    sorted(other.id for other in active_defaults if other.id != entity.id)
                )
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MULTIPLE_DEFAULTS_CODE,
                        message=(
                            f"ArtworkQualityProfile '{entity.id}' is "
                            "marked `is_default: true`, but so is/are: "
                            f"{other_ids} -- at most one CANON Quality "
                            "Profile should be the active default at a "
                            "time; default resolution will treat this as "
                            "ambiguous (no default) until it's resolved."
                        ),
                        location=entity.source_path,
                    )
                )

            for field_name in ("minimum_width", "minimum_height"):
                value = data.get(field_name)
                if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=INVALID_MINIMUM_DIMENSION_CODE,
                            message=(
                                f"ArtworkQualityProfile '{entity.id}' has "
                                f"`{field_name}: {value!r}`, which must be "
                                "a positive integer."
                            ),
                            location=entity.source_path,
                        )
                    )

            allowed_formats = data.get("allowed_formats")
            if isinstance(allowed_formats, list):
                if not allowed_formats:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=INVALID_ALLOWED_FORMATS_CODE,
                            message=(
                                f"ArtworkQualityProfile '{entity.id}' has "
                                "an empty `allowed_formats` -- no take "
                                "could ever pass its format check until "
                                "at least one value is added."
                            ),
                            location=entity.source_path,
                        )
                    )
                else:
                    unrecognized = [
                        str(fmt) for fmt in allowed_formats if str(fmt) not in SUPPORTED_FORMATS
                    ]
                    if unrecognized:
                        diagnostics.append(
                            Diagnostic(
                                severity=Severity.WARNING,
                                code=INVALID_ALLOWED_FORMATS_CODE,
                                message=(
                                    f"ArtworkQualityProfile '{entity.id}' "
                                    f"has unrecognized `allowed_formats` "
                                    f"value(s) {unrecognized}, which "
                                    f"aren't among {list(SUPPORTED_FORMATS)} "
                                    "(the formats this Foundation's own "
                                    "generation-time validation actually "
                                    "supports)."
                                ),
                                location=entity.source_path,
                            )
                        )

            for field_name in _REQUIRE_FLAG_FIELDS:
                value = data.get(field_name)
                if not isinstance(value, bool):
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=INVALID_REQUIRE_FLAG_CODE,
                            message=(
                                f"ArtworkQualityProfile '{entity.id}' has "
                                f"`{field_name}: {value!r}`, which must be "
                                "`true` or `false`."
                            ),
                            location=entity.source_path,
                        )
                    )

        # Cross-entity check: which ArtworkTakes actually recorded a
        # `quality.quality_profile_id` that no longer resolves.
        for take in canon.by_type("ArtworkTake"):
            quality_block = take.data.get("quality") or {}
            quality_profile_id = quality_block.get("quality_profile_id")
            if not quality_profile_id:
                continue

            profile_entity = canon.entities.get(quality_profile_id)
            if profile_entity is None or profile_entity.type != "ArtworkQualityProfile":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=NOT_FOUND_CODE,
                        message=(
                            f"ArtworkTake '{take.id}' records "
                            f"`quality.quality_profile_id: "
                            f"{quality_profile_id!r}`, but no such "
                            "ArtworkQualityProfile exists in the Canon."
                        ),
                        location=take.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
