"""`resolve_character_appearance()` -- turns one `CharacterAppearance`
Canon entity into a normalized, provider-agnostic `ResolvedAppearance`
value. Mirrors `numeria_forge.style.resolver.resolve_style_bible()`'s
own shape and reasoning field-for-field (structural-only resolution,
never enforces vocabulary -- that's `CharacterAppearanceValidator`'s
job), deliberately contains no provider-specific behavior, and never
imports `numeria_forge.generation` or `numeria_forge.artwork`.

Distinct from `resolve_style_bible()` in exactly one structural way:
a StyleBible is Foundation-wide (`default_style_bible_id()` picks the
one unambiguous CANON StyleBible), while a CharacterAppearance is
per-Character (`find_appearance_for_character()` picks the one
unambiguous CANON CharacterAppearance whose `character` field points
at a given Character id).
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.domain.canon.canon import Canon

#: Bumped whenever this module's own normalization *shape* changes --
#: not whenever a CharacterAppearance's own content changes. Mirrors
#: `style.resolver.STYLE_RESOLVER_VERSION`'s own reasoning, recorded
#: alongside `appearance_id` wherever a resolved appearance flows into
#: provenance (see `artwork.prompt.ArtworkPrompt.appearance_version`).
APPEARANCE_RESOLVER_VERSION = "1.1"


class AppearanceResolutionError(Exception):
    """Raised when `appearance_id` doesn't resolve to a real, CANON
    `CharacterAppearance` entity with every governed field present --
    a structural problem, never a vocabulary/semantic one (an
    unrecognized `height` value, a duplicate accessory, ...), which is
    `CharacterAppearanceValidator`'s job to flag as a WARNING instead.
    An Appearance Bible that's still being authored (missing a field)
    simply can't be resolved yet; that's not the same as it being
    wrong."""


@dataclass(frozen=True)
class ResolvedDiversityAttributes:
    """v1.6.8 -- "Character Diversity Attributes". The optional
    `diversity_attributes` block, normalized the same way every other
    part of a `ResolvedAppearance` is: named fields only, strings
    stripped, list fields flattened to tuples. `hair_texture`/
    `body_type`/`eye_shape`/`age_range` are closed-vocabulary fields
    (see `appearance.vocabulary.DIVERSITY_ATTRIBUTE_VOCABULARY`) but --
    exactly like `height` elsewhere in this module -- resolution never
    enforces that vocabulary itself; an unrecognized value still
    resolves, it's `CharacterAppearanceValidator`'s job to flag it as
    a WARNING. `disability_traits`/`cultural_signifiers` are open
    freeform lists, the same "too varied and too personal for a fixed
    enum" reasoning `accessories`/`forbidden` already follow.

    v1.9.0 -- "Character Diversity Attributes" (extension) adds eight
    more open freeform scalar fields (see
    `appearance.vocabulary.DIVERSITY_FREEFORM_FIELDS`) plus the two new
    closed-vocabulary fields above -- richer structured appearance
    detail for representing a diverse cast, still entirely optional and
    still never enforced here."""

    hair_texture: str | None = None
    body_type: str | None = None
    disability_traits: tuple[str, ...] = ()
    cultural_signifiers: tuple[str, ...] = ()
    #: v1.9.0 additions below -- closed vocabulary.
    eye_shape: str | None = None
    age_range: str | None = None
    #: v1.9.0 additions below -- open freeform.
    hair_style: str | None = None
    hair_length: str | None = None
    nose_profile: str | None = None
    lips: str | None = None
    jaw_shape: str | None = None
    cheekbones: str | None = None
    freckles: str | None = None
    facial_hair: str | None = None


@dataclass(frozen=True)
class ResolvedAppearance:
    """One normalized, governed appearance specification -- exactly
    what `artwork.prompt.build_portrait_prompt()` folds into a
    governed prompt's text when a caller opts in. Every field here
    traces directly to one `CharacterAppearance` Canon field; this
    dataclass adds no computed/derived fields of its own beyond basic
    type normalization (strings stripped, list fields flattened to
    tuples)."""

    appearance_id: str
    character_id: str
    name: str
    hair: str
    eyes: str
    face_shape: str
    build: str
    height: str
    skin_tone: str
    smile: str
    expression_range: tuple[str, ...]
    accessories: tuple[str, ...] = ()
    forbidden: tuple[str, ...] = ()
    description: str | None = None
    version: str = APPEARANCE_RESOLVER_VERSION
    #: v1.6.8 -- "Character Diversity Attributes". `None` when the
    #: `CharacterAppearance` entity has no `diversity_attributes` block at
    #: all -- the same "quiet if absent" convention every optional Bible
    #: extension in this codebase already follows, so every
    #: `CharacterAppearance` authored before this release keeps resolving
    #: exactly as it always did.
    diversity: ResolvedDiversityAttributes | None = None


#: Every governed field `resolve_character_appearance()` requires to
#: be non-empty before it will resolve at all -- mirrors
#: `REQUIRED_FIELDS_BY_TYPE["CharacterAppearance"]` in
#: `numeria_forge.domain.canon.prefixes` (the single source of truth
#: for *entity-load-time* required fields); this tuple exists
#: separately only because this resolver can be called standalone,
#: outside a full Canon load/validate pass, and should give the same
#: honest "which field is missing" message either way.
_REQUIRED_GOVERNED_FIELDS: tuple[str, ...] = (
    "hair",
    "eyes",
    "face_shape",
    "build",
    "height",
    "skin_tone",
    "smile",
)


def _string_list(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(item).strip() for item in value if str(item).strip())


def resolve_character_appearance(
    appearance_id: str, *, canon: Canon
) -> ResolvedAppearance:
    """Resolve one `CharacterAppearance` by id into a
    `ResolvedAppearance`. Raises `AppearanceResolutionError` if
    `appearance_id` doesn't resolve to a `CharacterAppearance` entity,
    that entity's `status` isn't `CANON` (same "only already-reviewed
    Canon feeds a governed prompt" gate `artwork.prompt`/
    `style.resolver` already apply), or any governed field is
    missing/empty."""

    entity = canon.entities.get(appearance_id)

    if entity is None or entity.type != "CharacterAppearance":
        raise AppearanceResolutionError(
            f"no CharacterAppearance found with id '{appearance_id}'"
        )

    if entity.get("status") != "CANON":
        raise AppearanceResolutionError(
            f"CharacterAppearance '{appearance_id}' has status "
            f"{entity.get('status')!r}, not 'CANON' -- only an "
            "already-reviewed Appearance Bible can govern a portrait."
        )

    character = entity.get("character")
    character_id = (
        str(character.get("id") or "").strip()
        if isinstance(character, dict)
        else ""
    )
    if not character_id:
        raise AppearanceResolutionError(
            f"CharacterAppearance '{appearance_id}' has no `character.id` "
            "to resolve."
        )

    values = {
        field_name: str(entity.get(field_name) or "").strip()
        for field_name in _REQUIRED_GOVERNED_FIELDS
    }
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise AppearanceResolutionError(
            f"CharacterAppearance '{appearance_id}' is missing required "
            f"governed field(s): {', '.join(missing)}."
        )

    expression_range = _string_list(entity.get("expression_range"))
    if not expression_range:
        raise AppearanceResolutionError(
            f"CharacterAppearance '{appearance_id}' has no "
            "`expression_range` entries to resolve."
        )

    description_raw = entity.get("description")
    description = str(description_raw).strip() if description_raw else None
    description = description or None

    diversity_block = entity.get("diversity_attributes")
    diversity: ResolvedDiversityAttributes | None = None
    if isinstance(diversity_block, dict):
        hair_texture = str(diversity_block.get("hair_texture") or "").strip() or None
        body_type = str(diversity_block.get("body_type") or "").strip() or None
        disability_traits = _string_list(diversity_block.get("disability_traits"))
        cultural_signifiers = _string_list(diversity_block.get("cultural_signifiers"))
        #  v1.9.0 -- "Character Diversity Attributes" (extension).
        eye_shape = str(diversity_block.get("eye_shape") or "").strip() or None
        age_range = str(diversity_block.get("age_range") or "").strip() or None
        hair_style = str(diversity_block.get("hair_style") or "").strip() or None
        hair_length = str(diversity_block.get("hair_length") or "").strip() or None
        nose_profile = str(diversity_block.get("nose_profile") or "").strip() or None
        lips = str(diversity_block.get("lips") or "").strip() or None
        jaw_shape = str(diversity_block.get("jaw_shape") or "").strip() or None
        cheekbones = str(diversity_block.get("cheekbones") or "").strip() or None
        freckles = str(diversity_block.get("freckles") or "").strip() or None
        facial_hair = str(diversity_block.get("facial_hair") or "").strip() or None
        if any(
            (
                hair_texture,
                body_type,
                disability_traits,
                cultural_signifiers,
                eye_shape,
                age_range,
                hair_style,
                hair_length,
                nose_profile,
                lips,
                jaw_shape,
                cheekbones,
                freckles,
                facial_hair,
            )
        ):
            diversity = ResolvedDiversityAttributes(
                hair_texture=hair_texture,
                body_type=body_type,
                disability_traits=disability_traits,
                cultural_signifiers=cultural_signifiers,
                eye_shape=eye_shape,
                age_range=age_range,
                hair_style=hair_style,
                hair_length=hair_length,
                nose_profile=nose_profile,
                lips=lips,
                jaw_shape=jaw_shape,
                cheekbones=cheekbones,
                freckles=freckles,
                facial_hair=facial_hair,
            )

    return ResolvedAppearance(
        appearance_id=entity.id,
        character_id=character_id,
        name=str(entity.get("name") or entity.id),
        hair=values["hair"],
        eyes=values["eyes"],
        face_shape=values["face_shape"],
        build=values["build"],
        height=values["height"],
        skin_tone=values["skin_tone"],
        smile=values["smile"],
        expression_range=expression_range,
        accessories=_string_list(entity.get("accessories")),
        forbidden=_string_list(entity.get("forbidden")),
        description=description,
        diversity=diversity,
    )


def find_appearance_for_character(
    character_id: str, *, canon: Canon
) -> str | None:
    """The Character's one current CANON `CharacterAppearance` id, or
    `None` if that's ambiguous. v1.8.0 -- "Character Appearance
    Approval & Publishing Workflow" extended this from "the one
    unambiguous CANON record" (its entire v1.2.0-v1.7.0 behavior) to a
    two-tier lookup, because a Character may now legitimately have
    *several* CANON Appearance Bibles at once -- an approved revision
    chain's Archived Canon predecessors, kept around for history
    (`previous_revision_id`), stay `status: CANON` rather than being
    demoted, exactly as `CharacterReferenceSet`'s own superseded-but-
    still-CANON records do for `is_active`:

    1. If exactly one CANON candidate for this Character carries the
       explicit `is_default: true` flag (mirrors
       `reference.resolver.find_active_reference_set_for_character()`'s
       own `is_active` gate), that one wins -- this is the only path a
       Character with more than one CANON Appearance Bible can ever
       resolve through.
    2. Otherwise, fall back to the pre-v1.8.0 rule -- if there is
       exactly one CANON candidate at all (regardless of `is_default`,
       which won't even be present on a record authored before this
       release), that one is still this Character's appearance. This
       is what keeps every pre-v1.8.0 Foundation resolving identically
       without a migration (AC-10): a Character with a single,
       untouched CANON Appearance Bible needs no `is_default` flag to
       keep working.

    Two or more CANON candidates with no single one marked default is
    treated as ambiguous (`None`), same as before -- `resolve_
    character_appearance()` never guesses."""

    candidates = tuple(
        entity
        for entity in canon.by_type("CharacterAppearance")
        if entity.get("status") == "CANON"
        and isinstance(entity.get("character"), dict)
        and str(entity.get("character", {}).get("id") or "").strip()
        == character_id
    )

    defaults = tuple(
        entity for entity in candidates if entity.get("is_default") is True
    )
    if len(defaults) == 1:
        return defaults[0].id
    if len(defaults) > 1:
        return None

    if len(candidates) == 1:
        return candidates[0].id
    return None
