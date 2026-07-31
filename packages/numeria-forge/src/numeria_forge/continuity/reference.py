"""`resolve_identity_reference()` -- the spec's own "Identity
Reference Resolution" order, verbatim:

    1. Approved Character Reference Set
    2. Published default Character Appearance
    3. Published character artwork marked as identity reference
    4. Existing published take selected by a producer

(v1.16.0 -- "Character Identity Consistency for Production"). Every
tier here ultimately resolves to one `CharacterAppearance` id -- the
record `continuity.evaluator.evaluate_character_identity()` actually
diffs a candidate take's own Appearance against (see that module's own
docstring for why an *Appearance's identity snapshot*, not a
`CharacterReferenceSet`'s reference images themselves, is what gets
compared: this Foundation has no image-pixel comparison capability at
all, so "which Appearance Bible governs this Character's identity
right now" is the one honest, structural signal available).

Tier 1 (Reference Set) and tier 2 (default Appearance) both already
have a dedicated per-Character lookup elsewhere in this Foundation --
`reference.resolver.find_active_reference_set_for_character()` and
`appearance.resolver.find_appearance_for_character()` -- reused here
rather than re-implemented; a `CharacterReferenceSet`'s own
`character.id` pointer is what tier 1 uses to reach the *same*
Character's default Appearance, since a reference set is scoped
per-Character exactly like an Appearance Bible is. Tier 3 (an
"identity reference" Artwork) falls back to the Character's own
published portrait take's `generation.appearance_id`, when one exists
and tiers 1-2 do not -- there is no dedicated
`is_identity_reference` flag on `Artwork`/`ArtworkTake` in this
release (a real, deliberately-scoped-out enrichment; see this
package's own scope-cut notes), so tier 3 reads the Character's
`HAS_ARTWORK` Artwork's own published take instead. Tier 4 (a
producer-selected take) is not a Canon lookup at all -- it is the
`override_appearance_id` parameter every caller of
`resolve_identity_reference()` may supply, which always wins outright
when present."""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.appearance.resolver import find_appearance_for_character
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.reference.resolver import find_active_reference_set_for_character

SOURCE_PRODUCER_SELECTED = "producer_selected"
SOURCE_REFERENCE_SET = "reference_set"
SOURCE_DEFAULT_APPEARANCE = "default_appearance"
SOURCE_IDENTITY_REFERENCE_ARTWORK = "identity_reference_artwork"


@dataclass(frozen=True)
class ResolvedIdentityReference:
    """Which `CharacterAppearance` currently governs one Character's
    identity, and which of the spec's four tiers produced it -- the
    `source`/`reference_set_id` fields exist purely for provenance
    display (a `CharacterIdentityResult`'s own `reference_source`/
    `reference_set_id`), never branched on by the evaluator itself,
    which only ever needs `appearance_id`."""

    source: str
    appearance_id: str
    reference_set_id: str | None = None


def _published_appearance_id_from_artwork(
    character_id: str, *, canon: Canon
) -> str | None:
    """Tier 3 -- the Character's own `Artwork` portrait slot's
    currently-published take's `generation.appearance_id`, if any.
    Reused rather than re-derived: `Artwork` entities carry a
    `character: {id: ...}` pointer (the same shape every other
    per-Character Bible uses), and an `ArtworkTake` fulfilling that
    slot carries `artwork: {id: ...}` back to it -- the exact
    `HAS_ARTWORK_TAKE` relationship `artwork.pipeline.generate_take()`
    already writes."""

    artworks = tuple(
        entity
        for entity in canon.by_type("Artwork")
        if isinstance(entity.get("character"), dict)
        and str(entity.get("character", {}).get("id") or "").strip() == character_id
    )
    if not artworks:
        return None

    for artwork in artworks:
        takes = tuple(
            entity
            for entity in canon.by_type("ArtworkTake")
            if isinstance(entity.get("artwork"), dict)
            and str(entity.get("artwork", {}).get("id") or "").strip() == artwork.id
            and entity.get("published") is True
        )
        for take in takes:
            appearance_id = str((take.get("generation") or {}).get("appearance_id") or "")
            if appearance_id:
                return appearance_id

    return None


def resolve_identity_reference(
    character_id: str,
    *,
    canon: Canon,
    override_appearance_id: str | None = None,
) -> ResolvedIdentityReference | None:
    """Resolve one Character's governing identity reference through
    the spec's own four-tier order. Returns `None` if nothing resolves
    at any tier -- the caller's own job to report this as
    `continuity.model.SKIPPED` with reason "Reference Set Missing",
    never as a failure (see the spec's own Scenario 4)."""

    if override_appearance_id:
        return ResolvedIdentityReference(
            source=SOURCE_PRODUCER_SELECTED,
            appearance_id=override_appearance_id,
        )

    reference_set_id = find_active_reference_set_for_character(character_id, canon=canon)
    if reference_set_id is not None:
        appearance_id = find_appearance_for_character(character_id, canon=canon)
        if appearance_id is not None:
            return ResolvedIdentityReference(
                source=SOURCE_REFERENCE_SET,
                appearance_id=appearance_id,
                reference_set_id=reference_set_id,
            )

    appearance_id = find_appearance_for_character(character_id, canon=canon)
    if appearance_id is not None:
        return ResolvedIdentityReference(
            source=SOURCE_DEFAULT_APPEARANCE,
            appearance_id=appearance_id,
        )

    artwork_appearance_id = _published_appearance_id_from_artwork(character_id, canon=canon)
    if artwork_appearance_id is not None:
        return ResolvedIdentityReference(
            source=SOURCE_IDENTITY_REFERENCE_ARTWORK,
            appearance_id=artwork_appearance_id,
        )

    return None
