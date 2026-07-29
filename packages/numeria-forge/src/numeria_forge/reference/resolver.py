"""`resolve_character_reference_set()` -- turns one `CharacterReferenceSet`
Canon entity into a normalized, provider-agnostic
`ResolvedCharacterReferenceSet` value (v1.5.0 -- "Character Reference
Set Foundation"). Mirrors `numeria_forge.appearance.resolver.
resolve_character_appearance()`'s own shape and reasoning field-for-
field (structural-only resolution, never enforces the `role`
vocabulary -- that's `CharacterReferenceSetValidator`'s job), scoped
per-Character exactly like `CharacterAppearance` is.

Distinct from every prior Bible resolver in one important way: a
`CharacterReferenceSet`'s own governed content doesn't live entirely
on the entity itself -- each `references[]` entry is a pointer
(`{role, artwork_take_id}`) to a real `ArtworkTake` elsewhere in
Canon, so resolution here also reads those `ArtworkTake` records and
folds their own `image.checksum`/`published` state into the resolved
value. This is the "Canon Rule" the v1.5.0 spec itself states most
directly: "References must point only to Published Artwork Takes...
Never arbitrary uploaded images" -- enforced *here*, structurally,
not left to `CharacterReferenceSetValidator`'s own WARNING-level
governance sweep (which additionally flags the same problem for
visibility during authoring, before anyone tries to actually resolve
or generate against it).
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.domain.canon.canon import Canon

#: Bumped whenever this module's own normalization *shape* changes --
#: not whenever a CharacterReferenceSet's own content changes. Mirrors
#: `APPEARANCE_RESOLVER_VERSION`'s own reasoning, recorded alongside
#: `reference_set_id` wherever a resolved reference set flows into
#: provenance (an `ArtworkTake`'s own `generation.reference_set_version`).
REFERENCE_RESOLVER_VERSION = "1.0"


class ReferenceResolutionError(Exception):
    """Raised when `reference_set_id` doesn't resolve to a real,
    CANON `CharacterReferenceSet` entity with every governed field
    present, or when any one of its `references[]` entries doesn't
    point at a real, *published* `ArtworkTake` -- both structural
    problems, never vocabulary/semantic ones (an unrecognized `role`,
    a duplicate role, a missing-but-optional role, ...), which is
    `CharacterReferenceSetValidator`'s job to flag as a WARNING
    instead. A reference set still being assembled (missing a field,
    or pointing at a take that hasn't been published yet) simply
    can't be resolved yet; that's not the same as it being wrong."""


@dataclass(frozen=True)
class ResolvedReferenceAsset:
    """One normalized reference pointer -- exactly what a reference-
    capable `ArtworkProvider`/`GenerationProvider` receives alongside
    a governed prompt's text. `image_path` is this take's own image
    file, resolved from its `source_path` (the same "entity directory
    contains its own media" convention `numeria_forge.quality.take.
    evaluate_artwork_take()` already reads `image_path` from) --
    absolute enough for a provider to actually open the file, never a
    guess."""

    role: str
    artwork_take_id: str
    checksum: str
    image_path: str


@dataclass(frozen=True)
class ResolvedCharacterReferenceSet:
    """One normalized, governed reference specification -- exactly
    what `artwork.prompt.build_portrait_prompt()` carries through
    (structurally, never as prompt text -- see that module's own
    reasoning) onto a governed `ArtworkPrompt`. Every field here
    traces directly to one `CharacterReferenceSet` Canon field plus
    the `ArtworkTake` records its `references[]` point at; this
    dataclass adds no computed/derived fields of its own beyond basic
    type normalization."""

    reference_set_id: str
    character_id: str
    name: str
    references: tuple[ResolvedReferenceAsset, ...]
    version: str = REFERENCE_RESOLVER_VERSION


def resolve_character_reference_set(
    reference_set_id: str, *, canon: Canon
) -> ResolvedCharacterReferenceSet:
    """Resolve one `CharacterReferenceSet` by id into a
    `ResolvedCharacterReferenceSet`. Raises `ReferenceResolutionError`
    if `reference_set_id` doesn't resolve to a `CharacterReferenceSet`
    entity, that entity's `status` isn't `CANON`, `character.id` is
    missing, `references` is empty, or any one `references[]` entry is
    missing `role`/`artwork_take_id`, doesn't resolve to a real
    `ArtworkTake`, that take isn't `published`, or that take has no
    recorded `image.checksum`."""

    entity = canon.entities.get(reference_set_id)

    if entity is None or entity.type != "CharacterReferenceSet":
        raise ReferenceResolutionError(
            f"no CharacterReferenceSet found with id '{reference_set_id}'"
        )

    if entity.get("status") != "CANON":
        raise ReferenceResolutionError(
            f"CharacterReferenceSet '{reference_set_id}' has status "
            f"{entity.get('status')!r}, not 'CANON' -- only an "
            "already-reviewed reference set can govern generation."
        )

    character = entity.get("character")
    character_id = (
        str(character.get("id") or "").strip()
        if isinstance(character, dict)
        else ""
    )
    if not character_id:
        raise ReferenceResolutionError(
            f"CharacterReferenceSet '{reference_set_id}' has no "
            "`character.id` to resolve."
        )

    references_raw = entity.get("references")
    if not isinstance(references_raw, list) or not references_raw:
        raise ReferenceResolutionError(
            f"CharacterReferenceSet '{reference_set_id}' has no "
            "`references` entries to resolve."
        )

    resolved_references: list[ResolvedReferenceAsset] = []

    for index, entry in enumerate(references_raw):
        if not isinstance(entry, dict):
            raise ReferenceResolutionError(
                f"CharacterReferenceSet '{reference_set_id}' has a "
                f"malformed `references[{index}]` entry (expected a "
                "mapping with `role`/`artwork_take_id`)."
            )

        role = str(entry.get("role") or "").strip()
        artwork_take_id = str(entry.get("artwork_take_id") or "").strip()

        if not role or not artwork_take_id:
            raise ReferenceResolutionError(
                f"CharacterReferenceSet '{reference_set_id}' has a "
                f"`references[{index}]` entry missing `role` and/or "
                "`artwork_take_id`."
            )

        take = canon.entities.get(artwork_take_id)
        if take is None or take.type != "ArtworkTake":
            raise ReferenceResolutionError(
                f"CharacterReferenceSet '{reference_set_id}' references "
                f"'{artwork_take_id}' for role {role!r}, but no such "
                "ArtworkTake exists in the Canon."
            )

        if not take.get("published"):
            raise ReferenceResolutionError(
                f"CharacterReferenceSet '{reference_set_id}' references "
                f"ArtworkTake '{artwork_take_id}' for role {role!r}, but "
                "that take is not published -- references must point "
                "only to published Artwork Takes, never arbitrary or "
                "still-under-review images."
            )

        image = take.get("image") or {}
        checksum = str(image.get("checksum") or "").strip()
        if not checksum:
            raise ReferenceResolutionError(
                f"ArtworkTake '{artwork_take_id}' (referenced by "
                f"CharacterReferenceSet '{reference_set_id}' for role "
                f"{role!r}) has no recorded `image.checksum`."
            )

        image_path = str(take.source_path.parent / str(image.get("path") or ""))

        resolved_references.append(
            ResolvedReferenceAsset(
                role=role,
                artwork_take_id=artwork_take_id,
                checksum=checksum,
                image_path=image_path,
            )
        )

    return ResolvedCharacterReferenceSet(
        reference_set_id=entity.id,
        character_id=character_id,
        name=str(entity.get("name") or entity.id),
        references=tuple(resolved_references),
    )


def find_active_reference_set_for_character(
    character_id: str, *, canon: Canon
) -> str | None:
    """The one unambiguous CANON `CharacterReferenceSet` id with
    `is_active: true` whose `character.id` points at `character_id`,
    or `None` if zero or more than one exists. Mirrors
    `appearance.resolver.find_appearance_for_character()`'s own
    per-Character scoping, plus an explicit `is_active` gate (rather
    than "the one unambiguous CANON record" alone) so a Foundation can
    keep a superseded reference set around, still CANON, for history,
    without it ever being ambiguously picked up as the active one --
    the same reasoning `default_composition_bible_id()`'s own explicit
    `is_default` field already established, applied here per-Character
    instead of Foundation-wide."""

    candidates = tuple(
        entity
        for entity in canon.by_type("CharacterReferenceSet")
        if entity.get("status") == "CANON"
        and entity.get("is_active") is True
        and isinstance(entity.get("character"), dict)
        and str(entity.get("character", {}).get("id") or "").strip()
        == character_id
    )
    if len(candidates) == 1:
        return candidates[0].id
    return None
