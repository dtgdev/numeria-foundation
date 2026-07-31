"""`evaluate_character_identity()` -- the core, pure check logic behind
Character Identity Continuity evaluation (v1.16.0 -- "Character
Identity Consistency for Production").

This evaluator is, by deliberate design, exactly as structural and
provenance-based as `numeria_forge.quality.evaluator.evaluate()`
already is -- it never looks at pixels, never runs a vision model, and
never fabricates a "character-consistency percentage" this Foundation
has no way to actually measure. What it *can* do, honestly: compare
the identity-defining fields of the `CharacterAppearance` a candidate
take was actually generated from against the identity-defining fields
of whichever `CharacterAppearance` currently governs that Character's
identity (resolved by `continuity.reference.resolve_identity_reference()`),
using the exact same field comparison
`numeria_forge.appearance.identity_lock.identity_snapshot()` already
performs for the Character Identity Lock Rule's own publish-time gate.
A mismatch here is a real, meaningful signal -- it means the take was
generated from a stale or different Appearance record than the one
currently governing the Character -- even though it cannot see
whether the *generated pixels* actually drifted from that Appearance
(a real, separate, and much harder problem this release does not
attempt to solve; see docs/architecture/CHARACTER_IDENTITY_CONSISTENCY.md's
"Known Evaluator Limitations" section for the full accounting).

Natural variation (expression, pose, camera angle, lighting, ...) is
handled for free, not through any special-case logic: those concepts
are never part of `CharacterAppearance`'s own identity-defining
fields, so they can never appear in a diff produced by this evaluator
at all -- see the spec's own Scenario 3.
"""

from __future__ import annotations

from numeria_forge.appearance.identity_lock import identity_snapshot
from numeria_forge.continuity.model import (
    CONTINUITY_EVALUATOR_VERSION,
    EVALUATION_ERROR,
    FAILED,
    NEEDS_REVIEW,
    PASSED,
    SKIPPED,
    CharacterIdentityResult,
    DriftEntry,
)
from numeria_forge.continuity.reference import ResolvedIdentityReference
from numeria_forge.continuity.resolver import ResolvedCharacterContinuityProfile
from numeria_forge.domain.canon.canon import Canon

#: Human-readable label per locked-trait key, for `DriftEntry.message`.
#: Falls back to the raw key (with a light cosmetic cleanup) for any
#: trait not listed here, so a future vocabulary addition never
#: crashes this evaluator.
_TRAIT_LABELS: dict[str, str] = {
    "hair": "Hair",
    "eyes": "Eyes",
    "face_shape": "Face Shape",
    "skin_tone": "Skin Tone",
    "height": "Height",
    "diversity_attributes.hair_texture": "Hair Texture",
    "diversity_attributes.body_type": "Body Type",
    "diversity_attributes.eye_shape": "Eye Shape",
    "diversity_attributes.age_range": "Age Range",
    "diversity_attributes.hair_style": "Hair Style",
    "diversity_attributes.nose_profile": "Nose Profile",
    "diversity_attributes.jaw_shape": "Jaw Shape",
    "diversity_attributes.facial_hair": "Facial Hair",
}


def _trait_label(trait: str) -> str:
    return _TRAIT_LABELS.get(trait, trait.replace("_", " ").replace(".", " ").title())


def _rollup_status(
    score: float, *, profile: ResolvedCharacterContinuityProfile
) -> str:
    if score >= profile.pass_threshold:
        return PASSED
    if score >= profile.review_threshold:
        return NEEDS_REVIEW
    return FAILED


def evaluate_character_identity(
    *,
    character_id: str,
    character_name: str,
    candidate_appearance_id: str | None,
    reference: ResolvedIdentityReference | None,
    profile: ResolvedCharacterContinuityProfile,
    canon: Canon,
) -> CharacterIdentityResult:
    """Evaluate one Character's identity continuity for one candidate
    take. `candidate_appearance_id` is the `CharacterAppearance` id
    the take was actually generated from (`generation.appearance_id`
    for a portrait take, or the matching entry in a scene take's own
    `generation.participant_appearance_ids` -- see
    `continuity.take.participating_characters_for_take()`).

    Returns a `SKIPPED` result (never `FAILED`) if either
    `candidate_appearance_id` or `reference` is `None` -- "This must
    not be reported as a failed identity score," per the spec's own
    Scenario 4. Returns an `EVALUATION_ERROR` result if either
    Appearance id fails to resolve to a real `CharacterAppearance`
    entity in `canon` (a dangling reference, never expected in
    practice, but handled explicitly rather than raising)."""

    if reference is None:
        return CharacterIdentityResult(
            character_id=character_id,
            character_name=character_name,
            status=SKIPPED,
            candidate_appearance_id=candidate_appearance_id,
            reason=(
                "No Character Reference Set or published Character "
                "Appearance could be resolved for this Character -- "
                "Reference Set Missing."
            ),
        )

    if not candidate_appearance_id:
        return CharacterIdentityResult(
            character_id=character_id,
            character_name=character_name,
            status=SKIPPED,
            reference_source=reference.source,
            reference_set_id=reference.reference_set_id,
            reference_appearance_id=reference.appearance_id,
            reason=(
                "This take carries no recorded Appearance Bible for this "
                "Character to compare against its identity reference."
            ),
        )

    # Fast path -- generated from the exact same Appearance record
    # currently governing this Character's identity. No snapshot diff
    # needed; they are trivially identical.
    if candidate_appearance_id == reference.appearance_id:
        return CharacterIdentityResult(
            character_id=character_id,
            character_name=character_name,
            status=PASSED,
            reference_source=reference.source,
            reference_set_id=reference.reference_set_id,
            reference_appearance_id=reference.appearance_id,
            candidate_appearance_id=candidate_appearance_id,
            score=1.0,
            reason="Generated from the same Appearance Bible that currently governs this Character's identity.",
        )

    reference_entity = canon.entities.get(reference.appearance_id)
    candidate_entity = canon.entities.get(candidate_appearance_id)

    if (
        reference_entity is None
        or reference_entity.type != "CharacterAppearance"
        or candidate_entity is None
        or candidate_entity.type != "CharacterAppearance"
    ):
        return CharacterIdentityResult(
            character_id=character_id,
            character_name=character_name,
            status=EVALUATION_ERROR,
            reference_source=reference.source,
            reference_set_id=reference.reference_set_id,
            reference_appearance_id=reference.appearance_id,
            candidate_appearance_id=candidate_appearance_id,
            reason=(
                "One or both CharacterAppearance records referenced by this "
                "evaluation could not be resolved."
            ),
        )

    reference_snapshot = identity_snapshot(reference_entity.data)
    candidate_snapshot = identity_snapshot(candidate_entity.data)

    drift: list[DriftEntry] = []
    for trait in profile.locked_traits:
        reference_value = reference_snapshot.get(trait, "")
        candidate_value = candidate_snapshot.get(trait, "")
        if reference_value != candidate_value:
            drift.append(
                DriftEntry(
                    trait=trait,
                    severity="warning",
                    message=(
                        f"{_trait_label(trait)} differs from the approved "
                        f"reference ('{reference_value or '(unset)'}' -> "
                        f"'{candidate_value or '(unset)'}')."
                    ),
                    reference_value=reference_value,
                    candidate_value=candidate_value,
                )
            )

    total_traits = len(profile.locked_traits) or 1
    score = 1.0 - (len(drift) / total_traits)
    status = _rollup_status(score, profile=profile)

    return CharacterIdentityResult(
        character_id=character_id,
        character_name=character_name,
        status=status,
        reference_source=reference.source,
        reference_set_id=reference.reference_set_id,
        reference_appearance_id=reference.appearance_id,
        candidate_appearance_id=candidate_appearance_id,
        score=round(score, 4),
        drift=tuple(drift),
        reason=(
            "Generated from a different Appearance Bible than the one "
            f"currently governing this Character's identity ({len(drift)} "
            f"of {total_traits} locked traits differ)."
            if drift
            else ""
        ),
    )
