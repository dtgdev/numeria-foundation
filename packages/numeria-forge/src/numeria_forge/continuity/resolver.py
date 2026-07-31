"""`resolve_character_continuity_profile()` -- turns one
`CharacterContinuityProfile` Canon entity into a normalized,
provider-agnostic `ResolvedCharacterContinuityProfile` value (v1.16.0
-- "Character Identity Consistency for Production"). Mirrors
`numeria_forge.quality.resolver.resolve_artwork_quality_profile()`'s
own shape and reasoning field-for-field: structural-only gate (entity
exists, correct type, `CANON` status, every governed field present and
of the right basic type), Foundation-wide (no per-Character/per-Book
pointer, same as `ArtworkQualityProfile`), at most one `is_default`,
deterministic, immutable output.

`locked_traits` is the one field this resolver validates against a
closed vocabulary rather than merely checking "is this a list of
strings" -- every entry must be one of
`numeria_forge.appearance.identity_lock.IDENTITY_DEFINING_FIELDS` or
`IDENTITY_DEFINING_DIVERSITY_FIELDS` (dotted `diversity_attributes.*`
form for the latter). This is a direct, deliberate reconciliation of a
tension in the release's own spec: its illustrative `locked_traits`
example list includes `signature_accessories` and
`default_costume_identity`, but the spec's own explicit instruction
elsewhere says "The exact locked traits must follow the existing
Character Identity Lock rules already introduced in the Character
diversity and appearance model" -- and that existing rule (v1.6.8/
v1.9.0) deliberately excludes accessories and costume as "how a
Character is depicted, not who they are." This resolver enforces the
existing rule, not the spec's own illustrative example -- see
docs/architecture/CHARACTER_IDENTITY_CONSISTENCY.md for the full
reconciliation writeup.
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.appearance.identity_lock import (
    IDENTITY_DEFINING_DIVERSITY_FIELDS,
    IDENTITY_DEFINING_FIELDS,
)
from numeria_forge.domain.canon.canon import Canon

#: Bumped whenever this module's own normalization *shape* changes --
#: not whenever a Continuity Profile's own content changes.
CONTINUITY_RESOLVER_VERSION = "1.0"

#: The one closed vocabulary a `CharacterContinuityProfile`'s own
#: `locked_traits` list may draw from -- exactly the existing
#: Character Identity Lock Rule's own two field tuples, combined and
#: with the diversity ones given their real dotted-path names.
ALLOWED_LOCKED_TRAITS: tuple[str, ...] = IDENTITY_DEFINING_FIELDS + tuple(
    f"diversity_attributes.{name}" for name in IDENTITY_DEFINING_DIVERSITY_FIELDS
)


class ContinuityProfileResolutionError(Exception):
    """Raised when `continuity_profile_id` doesn't resolve to a real,
    CANON `CharacterContinuityProfile` entity with every governed
    field present and well-typed, or `locked_traits` contains any
    entry outside `ALLOWED_LOCKED_TRAITS` -- a structural problem,
    never a governance-quality one (an inverted `pass`/`review`
    threshold, an empty `locked_traits` list), which is
    `CharacterContinuityValidator`'s job to flag as a WARNING
    instead."""


@dataclass(frozen=True)
class ResolvedCharacterContinuityProfile:
    """One normalized, governed continuity policy -- exactly what
    `continuity.evaluator.evaluate_character_identity()` checks a
    candidate/reference `CharacterAppearance` pair against, and what
    `continuity.take.evaluate_take_identity()`'s own reel/production
    gating reads `block_reel_publish_on_failure`/`allow_manual_override`
    from."""

    continuity_profile_id: str
    name: str
    pass_threshold: float
    review_threshold: float
    require_reference_set: bool
    block_reel_publish_on_failure: bool
    allow_manual_override: bool
    locked_traits: tuple[str, ...]
    version: str = CONTINUITY_RESOLVER_VERSION


def _coerce_unit_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and 0.0 <= float(value) <= 1.0:
        return float(value)
    return None


def _coerce_bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    return None


def resolve_character_continuity_profile(
    continuity_profile_id: str, *, canon: Canon
) -> ResolvedCharacterContinuityProfile:
    """Resolve one `CharacterContinuityProfile` by id. Raises
    `ContinuityProfileResolutionError` if it doesn't resolve to a
    `CharacterContinuityProfile` entity, that entity's `status` isn't
    `CANON`, `thresholds.pass`/`thresholds.review` aren't both real
    numbers in `[0, 1]` with `pass >= review`, any `policy.*` flag
    isn't a real boolean, or `locked_traits` is empty or contains any
    entry outside `ALLOWED_LOCKED_TRAITS`."""

    entity = canon.entities.get(continuity_profile_id)

    if entity is None or entity.type != "CharacterContinuityProfile":
        raise ContinuityProfileResolutionError(
            f"no CharacterContinuityProfile found with id '{continuity_profile_id}'"
        )

    if entity.get("status") != "CANON":
        raise ContinuityProfileResolutionError(
            f"CharacterContinuityProfile '{continuity_profile_id}' has status "
            f"{entity.get('status')!r}, not 'CANON' -- only an already-"
            "reviewed continuity profile can govern real evaluation."
        )

    missing: list[str] = []

    thresholds = entity.get("thresholds")
    thresholds = thresholds if isinstance(thresholds, dict) else {}
    pass_threshold = _coerce_unit_float(thresholds.get("pass"))
    review_threshold = _coerce_unit_float(thresholds.get("review"))
    if pass_threshold is None:
        missing.append("thresholds.pass")
    if review_threshold is None:
        missing.append("thresholds.review")
    if (
        pass_threshold is not None
        and review_threshold is not None
        and pass_threshold < review_threshold
    ):
        raise ContinuityProfileResolutionError(
            f"CharacterContinuityProfile '{continuity_profile_id}' has "
            f"thresholds.pass ({pass_threshold}) below thresholds.review "
            f"({review_threshold}) -- pass must be the higher bar."
        )

    policy = entity.get("policy")
    policy = policy if isinstance(policy, dict) else {}
    policy_flags: dict[str, bool] = {}
    for flag_name in (
        "require_reference_set",
        "block_reel_publish_on_failure",
        "allow_manual_override",
    ):
        coerced = _coerce_bool(policy.get(flag_name))
        if coerced is None:
            missing.append(f"policy.{flag_name}")
        else:
            policy_flags[flag_name] = coerced

    locked_traits_raw = entity.get("locked_traits")
    locked_traits = (
        tuple(str(trait).strip() for trait in locked_traits_raw if str(trait).strip())
        if isinstance(locked_traits_raw, list)
        else ()
    )
    if not locked_traits:
        missing.append("locked_traits")

    if missing:
        raise ContinuityProfileResolutionError(
            f"CharacterContinuityProfile '{continuity_profile_id}' is missing "
            f"or has an invalid value for required governed field(s): "
            f"{', '.join(missing)}."
        )

    unknown_traits = tuple(
        trait for trait in locked_traits if trait not in ALLOWED_LOCKED_TRAITS
    )
    if unknown_traits:
        raise ContinuityProfileResolutionError(
            f"CharacterContinuityProfile '{continuity_profile_id}' lists "
            f"locked_traits outside the existing Character Identity Lock "
            f"vocabulary: {', '.join(unknown_traits)}. Allowed: "
            f"{', '.join(ALLOWED_LOCKED_TRAITS)}."
        )

    return ResolvedCharacterContinuityProfile(
        continuity_profile_id=entity.id,
        name=str(entity.get("name") or entity.id),
        pass_threshold=pass_threshold,  # type: ignore[arg-type]
        review_threshold=review_threshold,  # type: ignore[arg-type]
        require_reference_set=policy_flags["require_reference_set"],
        block_reel_publish_on_failure=policy_flags["block_reel_publish_on_failure"],
        allow_manual_override=policy_flags["allow_manual_override"],
        locked_traits=locked_traits,
    )


def default_continuity_profile_id(canon: Canon) -> str | None:
    """The Foundation's one unambiguous default `CharacterContinuityProfile`
    id, or `None` if zero or more than one CANON record has
    `is_default: true`. Mirrors `default_artwork_quality_profile_id()`'s
    own conservative reasoning."""

    candidates = tuple(
        entity
        for entity in canon.by_type("CharacterContinuityProfile")
        if entity.get("status") == "CANON" and entity.get("is_default") is True
    )
    if len(candidates) == 1:
        return candidates[0].id
    return None
