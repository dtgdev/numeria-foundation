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
APPEARANCE_RESOLVER_VERSION = "1.0"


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
    )


def find_appearance_for_character(
    character_id: str, *, canon: Canon
) -> str | None:
    """The one unambiguous CANON `CharacterAppearance` id whose
    `character.id` points at `character_id`, or `None` if zero or more
    than one exists. Mirrors
    `style.resolver.default_style_bible_id()`'s own conservative
    reasoning (never guessing among several candidates), scoped
    per-Character instead of Foundation-wide: `artwork.pipeline.
    generate_take()` calls this when generating a portrait for a given
    Character and no explicit `appearance_id` was supplied."""

    candidates = tuple(
        entity
        for entity in canon.by_type("CharacterAppearance")
        if entity.get("status") == "CANON"
        and isinstance(entity.get("character"), dict)
        and str(entity.get("character", {}).get("id") or "").strip()
        == character_id
    )
    if len(candidates) == 1:
        return candidates[0].id
    return None
