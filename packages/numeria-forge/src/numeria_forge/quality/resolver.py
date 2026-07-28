"""`resolve_artwork_quality_profile()` -- turns one `ArtworkQualityProfile`
Canon entity into a normalized, provider-agnostic
`ResolvedArtworkQualityProfile` value (v1.4.0 -- "Artwork Quality Gate
Foundation"). Mirrors `numeria_forge.composition.resolver.
resolve_composition_bible()`'s own shape and reasoning field-for-field:
structural-only gate (entity exists, correct type, `CANON` status,
every governed field present and of the right basic type), no
provider-specific behavior whatsoever, deterministic, immutable
output. Default resolution reads an explicit `is_default` governed
field, the same "may have multiple named profiles, at most one active
default" design `CompositionBible` already established -- a Foundation
might reasonably keep a strict "print" profile alongside a looser
"draft" one, only one of which is ever the *active* default at a time.

This module is deliberately never imported by `numeria_forge.artwork.
prompt` -- an `ArtworkQualityProfile` contributes nothing to prompt
text (see this package's own `__init__.py` docstring). It is read
exclusively by `numeria_forge.quality.evaluator.evaluate()` /
`numeria_forge.artwork.pipeline.evaluate_artwork_take()`, after
generation has already happened.
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.domain.canon.canon import Canon

#: Bumped whenever this module's own normalization *shape* changes --
#: not whenever a Quality Profile's own content changes. Mirrors
#: `COMPOSITION_RESOLVER_VERSION`'s own reasoning, recorded alongside
#: `quality_profile_id` wherever a resolved profile flows into
#: provenance (a `QualityReport`'s own `quality_profile_version`).
QUALITY_RESOLVER_VERSION = "1.0"


class QualityProfileResolutionError(Exception):
    """Raised when `quality_profile_id` doesn't resolve to a real,
    CANON `ArtworkQualityProfile` entity with every governed field
    present and well-typed -- a structural problem, never a
    governance-quality one (a non-positive `minimum_width`, an
    unrecognized `allowed_formats` entry, ...), which is
    `ArtworkQualityProfileValidator`'s job to flag as a WARNING
    instead. A Quality Profile that's still being authored (missing a
    field) simply can't be resolved yet; that's not the same as it
    being wrong."""


@dataclass(frozen=True)
class ResolvedArtworkQualityProfile:
    """One normalized, governed production contract -- exactly what
    `numeria_forge.quality.evaluator.evaluate()` checks a generated
    `ArtworkTake` against. Every field here traces directly to one
    `ArtworkQualityProfile` Canon field; this dataclass adds no
    computed/derived fields of its own beyond basic type
    normalization (ints coerced from Canon's own int/str storage,
    lists flattened to tuples)."""

    quality_profile_id: str
    name: str
    minimum_width: int
    minimum_height: int
    allowed_formats: tuple[str, ...]
    require_style_bible: bool
    require_appearance_bible: bool
    require_composition_bible: bool
    require_prompt_checksum: bool
    require_output_checksum: bool
    version: str = QUALITY_RESOLVER_VERSION


def _coerce_positive_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value > 0:
        return value
    return None


def _coerce_bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    return None


def resolve_artwork_quality_profile(
    quality_profile_id: str, *, canon: Canon
) -> ResolvedArtworkQualityProfile:
    """Resolve one `ArtworkQualityProfile` by id into a
    `ResolvedArtworkQualityProfile`. Raises
    `QualityProfileResolutionError` if `quality_profile_id` doesn't
    resolve to an `ArtworkQualityProfile` entity, that entity's
    `status` isn't `CANON` (same "only an already-reviewed Canon
    record can govern anything" gate every other Bible resolver in
    this Foundation already applies), `minimum_width`/`minimum_height`
    aren't positive integers, `allowed_formats` isn't a non-empty list
    of strings, or any `require_*` flag isn't a real boolean."""

    entity = canon.entities.get(quality_profile_id)

    if entity is None or entity.type != "ArtworkQualityProfile":
        raise QualityProfileResolutionError(
            f"no ArtworkQualityProfile found with id '{quality_profile_id}'"
        )

    if entity.get("status") != "CANON":
        raise QualityProfileResolutionError(
            f"ArtworkQualityProfile '{quality_profile_id}' has status "
            f"{entity.get('status')!r}, not 'CANON' -- only an "
            "already-reviewed Quality Profile can gate real artwork "
            "generation."
        )

    missing: list[str] = []

    minimum_width = _coerce_positive_int(entity.get("minimum_width"))
    if minimum_width is None:
        missing.append("minimum_width")

    minimum_height = _coerce_positive_int(entity.get("minimum_height"))
    if minimum_height is None:
        missing.append("minimum_height")

    allowed_formats_raw = entity.get("allowed_formats")
    allowed_formats = (
        tuple(str(fmt).strip() for fmt in allowed_formats_raw if str(fmt).strip())
        if isinstance(allowed_formats_raw, list)
        else ()
    )
    if not allowed_formats:
        missing.append("allowed_formats")

    require_flags: dict[str, bool] = {}
    for field_name in (
        "require_style_bible",
        "require_appearance_bible",
        "require_composition_bible",
        "require_prompt_checksum",
        "require_output_checksum",
    ):
        coerced = _coerce_bool(entity.get(field_name))
        if coerced is None:
            missing.append(field_name)
        else:
            require_flags[field_name] = coerced

    if missing:
        raise QualityProfileResolutionError(
            f"ArtworkQualityProfile '{quality_profile_id}' is missing or has "
            f"an invalid value for required governed field(s): "
            f"{', '.join(missing)}."
        )

    return ResolvedArtworkQualityProfile(
        quality_profile_id=entity.id,
        name=str(entity.get("name") or entity.id),
        minimum_width=minimum_width,  # type: ignore[arg-type]
        minimum_height=minimum_height,  # type: ignore[arg-type]
        allowed_formats=allowed_formats,
        require_style_bible=require_flags["require_style_bible"],
        require_appearance_bible=require_flags["require_appearance_bible"],
        require_composition_bible=require_flags["require_composition_bible"],
        require_prompt_checksum=require_flags["require_prompt_checksum"],
        require_output_checksum=require_flags["require_output_checksum"],
    )


def default_artwork_quality_profile_id(canon: Canon) -> str | None:
    """The Foundation's one unambiguous default Quality Profile id, or
    `None` if zero or more than one CANON `ArtworkQualityProfile` has
    `is_default: true`. Mirrors `default_composition_bible_id()`'s own
    conservative reasoning (never guess when ambiguous)."""

    candidates = tuple(
        entity
        for entity in canon.by_type("ArtworkQualityProfile")
        if entity.get("status") == "CANON" and entity.get("is_default") is True
    )
    if len(candidates) == 1:
        return candidates[0].id
    return None
