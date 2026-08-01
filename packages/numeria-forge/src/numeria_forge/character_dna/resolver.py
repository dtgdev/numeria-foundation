"""`resolve_character_dna()` -- turns one `CharacterDna` Canon entity
into a normalized, provider-agnostic `ResolvedCharacterDna` value
(v2.7.0 -- "Character DNA Studio"). Mirrors `numeria_forge.appearance.
resolver.resolve_character_appearance()`'s own shape and reasoning
field-for-field: structural-only resolution (never enforces
vocabulary -- that's `CharacterDnaValidator`'s job), per-Character
lookup (`find_dna_for_character()` mirrors `find_appearance_for_
character()`'s own default/CANON precedence exactly), no provider-
specific behavior, no import of `numeria_forge.generation`/
`numeria_forge.artwork`.

Character DNA is the release's own "single source of truth for
identity" principle -- everything here traces to one `character_dna:
{identity, biology, appearance, clothing, personality}` Canon block,
never duplicated into a competing shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from numeria_forge.domain.canon.canon import Canon

#: Bumped whenever this module's own normalization *shape* changes --
#: not whenever a CharacterDna's own content changes. Mirrors
#: `appearance.resolver.APPEARANCE_RESOLVER_VERSION`'s own reasoning.
DNA_RESOLVER_VERSION = "1.0"


class DnaResolutionError(Exception):
    """Raised when `dna_id` doesn't resolve to a real, CANON
    `CharacterDna` entity with every governed field present -- a
    structural problem, never a vocabulary one (an unrecognized
    `species` value), which is `CharacterDnaValidator`'s job to flag
    as a WARNING instead."""


@dataclass(frozen=True)
class ResolvedCharacterDna:
    """One normalized, governed DNA specification -- exactly what
    `artwork.prompt.build_portrait_prompt()` folds into a governed
    prompt's text, and what `character_dna.defaults`'s Voice/
    Animation/Story helper functions read from, when a caller opts
    in. Every field traces directly to one `character_dna` Canon
    sub-block; nested YAML blocks (`identity`/`biology`/`appearance`/
    `clothing`/`personality`) are flattened here into one dataclass,
    the same "named fields only, strings stripped, lists flattened to
    tuples" normalization every resolver in this codebase already
    applies."""

    dna_id: str
    character_id: str
    name: str
    # -- Canon Identity --
    canonical_name: str
    role: str
    mathematical_domain: str
    mathematical_symbol: str
    core_mission: str
    alias: str | None = None
    hero_title: str | None = None
    galaxy: str | None = None
    constellation: str | None = None
    archetype: str | None = None
    # -- Biological Identity --
    species: str = ""
    gender: str = ""
    ethnicity: str = ""
    age_category: str = ""
    approximate_age: str | None = None
    height: str | None = None
    body_build: str | None = None
    skin_tone: str | None = None
    hair_color: str | None = None
    hair_style: str | None = None
    eye_color: str | None = None
    facial_hair: str | None = None
    distinctive_features: tuple[str, ...] = ()
    # -- Clothing Identity --
    signature_outfit: str | None = None
    primary_colors: tuple[str, ...] = ()
    secondary_colors: tuple[str, ...] = ()
    footwear: str | None = None
    accessories: tuple[str, ...] = ()
    symbols: tuple[str, ...] = ()
    jewelry: tuple[str, ...] = ()
    cape: str | None = None
    hat: str | None = None
    weapons: tuple[str, ...] = ()
    mathematical_artifact: str | None = None
    # -- Personality DNA --
    core_personality: str | None = None
    strengths: tuple[str, ...] = ()
    weaknesses: tuple[str, ...] = ()
    leadership_style: str | None = None
    speech_style: str | None = None
    humor: str | None = None
    emotional_tone: str | None = None
    motivation: str | None = None
    fear: str | None = None
    greatest_goal: str | None = None
    version: str = DNA_RESOLVER_VERSION


_REQUIRED_GOVERNED_FIELDS: tuple[str, ...] = (
    "canonical_name",
    "role",
    "mathematical_domain",
    "mathematical_symbol",
    "core_mission",
)

_REQUIRED_BIOLOGY_FIELDS: tuple[str, ...] = (
    "species",
    "gender",
    "ethnicity",
    "age_category",
)


def _string_list(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(item).strip() for item in value if str(item).strip())


def _opt(block: dict, key: str) -> str | None:
    value = str(block.get(key) or "").strip()
    return value or None


def resolve_character_dna(dna_id: str, *, canon: Canon) -> ResolvedCharacterDna:
    """Resolve one `CharacterDna` by id into a `ResolvedCharacterDna`.
    Raises `DnaResolutionError` if `dna_id` doesn't resolve to a
    `CharacterDna` entity, that entity's `status` isn't `CANON`, or any
    of the ten governed fields (`REQUIRED_GOVERNED_FIELDS` in
    `character_dna.vocabulary`) is missing/empty."""

    entity = canon.entities.get(dna_id)
    if entity is None or entity.type != "CharacterDna":
        raise DnaResolutionError(f"no CharacterDna found with id '{dna_id}'")

    if entity.get("status") != "CANON":
        raise DnaResolutionError(
            f"CharacterDna '{dna_id}' has status {entity.get('status')!r}, "
            "not 'CANON' -- only an already-reviewed DNA record can govern "
            "generation."
        )

    character = entity.get("character")
    character_id = (
        str(character.get("id") or "").strip() if isinstance(character, dict) else ""
    )
    if not character_id:
        raise DnaResolutionError(
            f"CharacterDna '{dna_id}' has no `character.id` to resolve."
        )

    identity = entity.get("identity") if isinstance(entity.get("identity"), dict) else {}
    biology = entity.get("biology") if isinstance(entity.get("biology"), dict) else {}
    appearance = (
        entity.get("appearance") if isinstance(entity.get("appearance"), dict) else {}
    )
    clothing = entity.get("clothing") if isinstance(entity.get("clothing"), dict) else {}
    personality = (
        entity.get("personality") if isinstance(entity.get("personality"), dict) else {}
    )

    governed = {name: _opt(identity, name) for name in _REQUIRED_GOVERNED_FIELDS}
    biology_governed = {name: _opt(biology, name) for name in _REQUIRED_BIOLOGY_FIELDS}
    missing = [name for name, value in {**governed, **biology_governed}.items() if not value]
    if missing:
        raise DnaResolutionError(
            f"CharacterDna '{dna_id}' is missing required governed field(s): "
            f"{', '.join(missing)}."
        )

    return ResolvedCharacterDna(
        dna_id=entity.id,
        character_id=character_id,
        name=str(entity.get("name") or entity.id),
        canonical_name=governed["canonical_name"] or "",
        role=governed["role"] or "",
        mathematical_domain=governed["mathematical_domain"] or "",
        mathematical_symbol=governed["mathematical_symbol"] or "",
        core_mission=governed["core_mission"] or "",
        alias=_opt(identity, "alias"),
        hero_title=_opt(identity, "hero_title"),
        galaxy=_opt(identity, "galaxy"),
        constellation=_opt(identity, "constellation"),
        archetype=_opt(identity, "archetype"),
        species=biology_governed["species"] or "",
        gender=biology_governed["gender"] or "",
        ethnicity=biology_governed["ethnicity"] or "",
        age_category=biology_governed["age_category"] or "",
        approximate_age=_opt(biology, "approximate_age"),
        distinctive_features=_string_list(biology.get("distinctive_features")),
        height=_opt(appearance, "height"),
        body_build=_opt(appearance, "body_build"),
        skin_tone=_opt(appearance, "skin_tone"),
        hair_color=_opt(appearance, "hair_color"),
        hair_style=_opt(appearance, "hair_style"),
        eye_color=_opt(appearance, "eye_color"),
        facial_hair=_opt(appearance, "facial_hair"),
        signature_outfit=_opt(clothing, "signature_outfit"),
        primary_colors=_string_list(clothing.get("primary_colors")),
        secondary_colors=_string_list(clothing.get("secondary_colors")),
        footwear=_opt(clothing, "footwear"),
        accessories=_string_list(clothing.get("accessories")),
        symbols=_string_list(clothing.get("symbols")),
        jewelry=_string_list(clothing.get("jewelry")),
        cape=_opt(clothing, "cape"),
        hat=_opt(clothing, "hat"),
        weapons=_string_list(clothing.get("weapons")),
        mathematical_artifact=_opt(clothing, "mathematical_artifact"),
        core_personality=_opt(personality, "core_personality"),
        strengths=_string_list(personality.get("strengths")),
        weaknesses=_string_list(personality.get("weaknesses")),
        leadership_style=_opt(personality, "leadership_style"),
        speech_style=_opt(personality, "speech_style"),
        humor=_opt(personality, "humor"),
        emotional_tone=_opt(personality, "emotional_tone"),
        motivation=_opt(personality, "motivation"),
        fear=_opt(personality, "fear"),
        greatest_goal=_opt(personality, "greatest_goal"),
    )


def find_dna_for_character(character_id: str, *, canon: Canon) -> str | None:
    """The Character's one current CANON `CharacterDna` id, or `None`
    if that's ambiguous. Mirrors `appearance.resolver.
    find_appearance_for_character()`'s own two-tier lookup exactly:
    an explicit `is_default: true` record wins if exactly one exists;
    otherwise, a single unambiguous CANON candidate (regardless of
    `is_default`) still resolves; two or more with no single default
    is ambiguous."""

    candidates = tuple(
        entity
        for entity in canon.by_type("CharacterDna")
        if entity.get("status") == "CANON"
        and isinstance(entity.get("character"), dict)
        and str(entity.get("character", {}).get("id") or "").strip() == character_id
    )

    defaults = tuple(entity for entity in candidates if entity.get("is_default") is True)
    if len(defaults) == 1:
        return defaults[0].id
    if len(defaults) > 1:
        return None

    if len(candidates) == 1:
        return candidates[0].id
    return None
