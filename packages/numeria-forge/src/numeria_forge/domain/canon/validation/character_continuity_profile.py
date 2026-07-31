"""A CanonValidator for `CharacterContinuityProfile` entities (v1.16.0
-- "Character Identity Consistency for Production"). Mirrors
`ArtworkQualityProfileValidator`'s own split exactly:
`resolve_character_continuity_profile()` only ever raises on a
*structural* problem (entity missing, wrong status, a required field
completely absent or the wrong basic type, an inverted `pass`/`review`
threshold, a `locked_traits` entry outside the existing Character
Identity Lock Rule's own vocabulary) because it must be usable
mid-authoring and mid-evaluation; this validator instead flags
*semantic* governance problems in an otherwise-structurally-valid
record -- a missing name, an ambiguous default, thresholds so close
together that `needs_review` can barely ever be reached, a non-boolean
policy flag -- the same "resolver enforces the floor, validator warns
about quality" split every prior Bible/Profile validator in this
codebase follows.

One check is deliberately cross-entity rather than per-
`CharacterContinuityProfile` (`continuity-profile.not-found`): it scans
`ArtworkTake` records for `identity_evaluation.continuity_profile_id`
provenance (recorded by `evaluate_take_identity()`/the pipeline's own
inline evaluation onto every take's own `identity_evaluation:` block),
the same "real usage, computed from real Canon data" discipline
`ArtworkQualityProfileValidator`'s own cross-entity check already
applies.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- same
reasoning every other brand-new-type validator in this codebase
follows: today at most one proof-of-concept Continuity Profile exists
in the real Foundation, and nothing here should be build-blocking yet.
"""

from __future__ import annotations

from numeria_forge.continuity.resolver import ALLOWED_LOCKED_TRAITS
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

MISSING_NAME_CODE = "continuity-profile.missing-name"
INVALID_DEFAULT_CODE = "continuity-profile.invalid-default"
MULTIPLE_DEFAULTS_CODE = "continuity-profile.multiple-defaults"
INVALID_THRESHOLDS_CODE = "continuity-profile.invalid-thresholds"
NARROW_THRESHOLD_BAND_CODE = "continuity-profile.narrow-threshold-band"
INVALID_LOCKED_TRAITS_CODE = "continuity-profile.invalid-locked-traits"
INVALID_POLICY_FLAG_CODE = "continuity-profile.invalid-policy-flag"
NOT_FOUND_CODE = "continuity-profile.not-found"

_POLICY_FLAG_FIELDS: tuple[str, ...] = (
    "require_reference_set",
    "block_reel_publish_on_failure",
    "allow_manual_override",
)

#: Below this gap between `pass` and `review`, `needs_review` is
#: reachable only by an implausibly narrow score band -- a real
#: governance smell (most evaluations will land squarely in `passed`
#: or `failed`, with `needs_review` never meaningfully triggered),
#: worth a WARNING even though it's not structurally invalid.
_MINIMUM_HEALTHY_THRESHOLD_GAP = 0.05


class CharacterContinuityProfileValidator(CanonValidator):
    """Flag semantic governance problems in `CharacterContinuityProfile`
    records and in the `ArtworkTake` records that reference one:
    missing name, invalid/ambiguous default configuration, a
    non-numeric or out-of-range/inverted score threshold, an
    implausibly narrow `needs_review` band, a `locked_traits` entry
    outside the existing Character Identity Lock Rule's own
    vocabulary, a non-boolean policy flag, and a dangling
    `continuity_profile_id` reference."""

    @property
    def name(self) -> str:
        return "canon.continuity-profile.governance"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        profiles = canon.by_type("CharacterContinuityProfile")

        active_defaults = [
            candidate
            for candidate in profiles
            if candidate.data.get("status") == "CANON"
            and candidate.data.get("is_default") is True
        ]

        for entity in profiles:
            data = entity.data

            if not str(data.get("name") or "").strip():
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_NAME_CODE,
                        message=(
                            f"CharacterContinuityProfile '{entity.id}' has "
                            "no `name` -- every Continuity Profile should "
                            "be named before it's relied on to gate real "
                            "production publication."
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
                            f"CharacterContinuityProfile '{entity.id}' has "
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
                            f"CharacterContinuityProfile '{entity.id}' has "
                            "`is_default: true` but status "
                            f"{data.get('status')!r}, not 'CANON' -- only "
                            "an already-reviewed Continuity Profile can be "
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
                            f"CharacterContinuityProfile '{entity.id}' is "
                            "marked `is_default: true`, but so is/are: "
                            f"{other_ids} -- at most one CANON Continuity "
                            "Profile should be the active default at a "
                            "time; default resolution will treat this as "
                            "ambiguous (no default) until it's resolved."
                        ),
                        location=entity.source_path,
                    )
                )

            thresholds = data.get("thresholds")
            thresholds = thresholds if isinstance(thresholds, dict) else {}
            pass_threshold = thresholds.get("pass")
            review_threshold = thresholds.get("review")

            def _is_unit_number(value: object) -> bool:
                return (
                    not isinstance(value, bool)
                    and isinstance(value, (int, float))
                    and 0.0 <= float(value) <= 1.0
                )

            if not _is_unit_number(pass_threshold) or not _is_unit_number(review_threshold):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_THRESHOLDS_CODE,
                        message=(
                            f"CharacterContinuityProfile '{entity.id}' has "
                            f"thresholds.pass={pass_threshold!r}, "
                            f"thresholds.review={review_threshold!r} -- "
                            "both must be numbers between 0 and 1."
                        ),
                        location=entity.source_path,
                    )
                )
            elif pass_threshold < review_threshold:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_THRESHOLDS_CODE,
                        message=(
                            f"CharacterContinuityProfile '{entity.id}' has "
                            f"thresholds.pass ({pass_threshold}) below "
                            f"thresholds.review ({review_threshold}) -- "
                            "pass must be the higher bar."
                        ),
                        location=entity.source_path,
                    )
                )
            elif (pass_threshold - review_threshold) < _MINIMUM_HEALTHY_THRESHOLD_GAP:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=NARROW_THRESHOLD_BAND_CODE,
                        message=(
                            f"CharacterContinuityProfile '{entity.id}' has "
                            f"only a {pass_threshold - review_threshold:.2f} "
                            "gap between thresholds.pass "
                            f"({pass_threshold}) and thresholds.review "
                            f"({review_threshold}) -- `needs_review` may "
                            "rarely or never be reached in practice."
                        ),
                        location=entity.source_path,
                    )
                )

            locked_traits = data.get("locked_traits")
            if isinstance(locked_traits, list):
                unknown_traits = [
                    str(trait) for trait in locked_traits if str(trait) not in ALLOWED_LOCKED_TRAITS
                ]
                if unknown_traits:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=INVALID_LOCKED_TRAITS_CODE,
                            message=(
                                f"CharacterContinuityProfile '{entity.id}' "
                                f"lists locked_traits outside the existing "
                                f"Character Identity Lock vocabulary: "
                                f"{unknown_traits} -- allowed: "
                                f"{list(ALLOWED_LOCKED_TRAITS)}."
                            ),
                            location=entity.source_path,
                        )
                    )

            policy = data.get("policy")
            policy = policy if isinstance(policy, dict) else {}
            for field_name in _POLICY_FLAG_FIELDS:
                value = policy.get(field_name)
                if not isinstance(value, bool):
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=INVALID_POLICY_FLAG_CODE,
                            message=(
                                f"CharacterContinuityProfile '{entity.id}' "
                                f"has `policy.{field_name}: {value!r}`, "
                                "which must be `true` or `false`."
                            ),
                            location=entity.source_path,
                        )
                    )

        # Cross-entity check: which ArtworkTakes actually recorded an
        # `identity_evaluation.continuity_profile_id` that no longer
        # resolves.
        for take in canon.by_type("ArtworkTake"):
            identity_block = take.data.get("identity_evaluation") or {}
            continuity_profile_id = identity_block.get("continuity_profile_id")
            if not continuity_profile_id:
                continue

            profile_entity = canon.entities.get(continuity_profile_id)
            if profile_entity is None or profile_entity.type != "CharacterContinuityProfile":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=NOT_FOUND_CODE,
                        message=(
                            f"ArtworkTake '{take.id}' records "
                            "`identity_evaluation.continuity_profile_id: "
                            f"{continuity_profile_id!r}`, but no such "
                            "CharacterContinuityProfile exists in the "
                            "Canon."
                        ),
                        location=take.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
