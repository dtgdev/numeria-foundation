"""Stable diagnostic codes for Character Identity Continuity (v1.16.0
-- "Character Identity Consistency for Production"), exactly the eight
the spec's own "Diagnostics" section names, plus a per-trait drift
code family built from the same `identity.<trait>-drift` naming
convention as those eight. Mirrors `numeria_forge.quality.diagnostics`'
own "one specific code per real failure mode, never a single generic
`identity-failed` alone" discipline."""

from __future__ import annotations

from numeria_forge.continuity.model import CharacterIdentityResult, ContinuityReport

IDENTITY_DRIFT_CODE = "production.character-identity-drift"
IDENTITY_SCORE_LOW_CODE = "production.character-identity-score-low"
REFERENCE_MISSING_CODE = "production.character-reference-missing"
PROFILE_INVALID_CODE = "production.character-identity-profile-invalid"
EVALUATOR_ERROR_CODE = "production.character-identity-evaluator-error"
EVALUATION_SKIPPED_CODE = "production.character-identity-evaluation-skipped"
OVERRIDE_REQUIRED_CODE = "production.character-identity-override-required"
BLOCKS_PUBLICATION_CODE = "production.character-identity-blocks-publication"

#: Per-trait drift code family -- `identity.face-shape-drift`,
#: `identity.eye-shape-drift`, ... built from the same trait keys
#: `continuity.resolver.ALLOWED_LOCKED_TRAITS` validates against, so
#: the two can never drift out of sync with each other.
_DRIFT_CODE_OVERRIDES: dict[str, str] = {
    "diversity_attributes.hair_texture": "identity.hair-texture-drift",
    "diversity_attributes.body_type": "identity.body-proportion-drift",
    "diversity_attributes.eye_shape": "identity.eye-shape-drift",
    "diversity_attributes.age_range": "identity.age-drift",
    "diversity_attributes.hair_style": "identity.hair-style-drift",
    "diversity_attributes.nose_profile": "identity.nose-profile-drift",
    "diversity_attributes.jaw_shape": "identity.jaw-shape-drift",
    "diversity_attributes.facial_hair": "identity.facial-hair-drift",
    "hair": "identity.hair-color-drift",
    "eyes": "identity.eye-color-drift",
    "face_shape": "identity.face-shape-drift",
    "skin_tone": "identity.skin-tone-drift",
    "height": "identity.body-proportion-drift",
}


def drift_code_for_trait(trait: str) -> str:
    """The diagnostic code for one drifted locked trait -- falls back
    to a generic `identity.<slugified-trait>-drift` for any trait
    outside `_DRIFT_CODE_OVERRIDES` (there shouldn't be one, since
    every entry in `continuity.resolver.ALLOWED_LOCKED_TRAITS` is
    covered above, but this keeps the function total rather than
    raising for an unrecognized key)."""

    return _DRIFT_CODE_OVERRIDES.get(
        trait, f"identity.{trait.replace('.', '-').replace('_', '-')}-drift"
    )


def build_character_diagnostics(result: CharacterIdentityResult) -> list[dict]:
    """Every diagnostic one `CharacterIdentityResult` produces: one
    per-trait drift code for each `DriftEntry`, plus exactly one
    summary code reflecting the result's own status -- mirroring the
    quality package's own "one specific code per failed check, plus
    one summary line kept for backward compatibility" convention."""

    diagnostics: list[dict] = []

    for entry in result.drift:
        diagnostics.append(
            {
                "code": drift_code_for_trait(entry.trait),
                "message": f"{result.character_name}: {entry.message}",
                "character_id": result.character_id,
                "trait": entry.trait,
            }
        )

    if result.status == "skipped":
        diagnostics.append(
            {
                "code": REFERENCE_MISSING_CODE,
                "message": f"{result.character_name}: {result.reason}",
                "character_id": result.character_id,
            }
        )
    elif result.status == "evaluation_error":
        diagnostics.append(
            {
                "code": EVALUATOR_ERROR_CODE,
                "message": f"{result.character_name}: {result.reason}",
                "character_id": result.character_id,
            }
        )
    elif result.status in ("needs_review", "failed") and result.drift:
        diagnostics.append(
            {
                "code": IDENTITY_DRIFT_CODE,
                "message": (
                    f"{result.character_name}: identity continuity score "
                    f"{result.score} is below threshold "
                    f"({len(result.drift)} locked trait(s) drifted)."
                ),
                "character_id": result.character_id,
                "score": result.score,
            }
        )
        diagnostics.append(
            {
                "code": IDENTITY_SCORE_LOW_CODE,
                "message": f"{result.character_name}: score {result.score}.",
                "character_id": result.character_id,
                "score": result.score,
            }
        )

    if result.override is not None and result.status in ("needs_review", "failed"):
        diagnostics.append(
            {
                "code": OVERRIDE_REQUIRED_CODE,
                "message": (
                    f"{result.character_name}: continuity failure was "
                    "manually overridden."
                ),
                "character_id": result.character_id,
            }
        )

    return diagnostics


def build_take_diagnostics(report: ContinuityReport) -> list[dict]:
    """Every diagnostic one take's own `ContinuityReport` produces --
    every per-Character diagnostic, plus one take-level summary when
    the take's own rollup `status` is blocking."""

    diagnostics: list[dict] = []
    for character in report.characters:
        diagnostics.extend(build_character_diagnostics(character))

    if report.status in ("failed", "evaluation_error"):
        diagnostics.append(
            {
                "code": BLOCKS_PUBLICATION_CODE,
                "message": (
                    f"Take '{report.take_id}' has a blocking Character "
                    "Identity Continuity result and cannot publish without "
                    "regeneration or an approved override."
                ),
            }
        )

    return diagnostics
