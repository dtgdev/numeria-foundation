"""`resolve_style_bible()` -- turns one `StyleBible` Canon entity into
a normalized, provider-agnostic `ResolvedStyle` value. Deliberately
contains no provider-specific behavior whatsoever (per the v1.1.0
spec's own Acceptance Criteria): it never imports
`numeria_forge.generation` or `numeria_forge.artwork`, and
`ResolvedStyle` is a plain, frozen dataclass any caller -- the artwork
prompt builder, the Artwork Style Studio's "preview resolved style"
endpoint, a future non-artwork consumer -- can read without pulling in
generation machinery.

Mirrors `numeria_forge.production.resolver.resolve_production()`'s own
shape (one id in, one normalized value out, raising a single
domain-specific error on a structural problem) but operates over a
plain `Canon` rather than a `KnowledgeQuery` -- `numeria_forge.artwork
.pipeline`, this resolver's primary caller, only ever has a `Canon`
loaded via `CanonLoader().load(knowledge_root)` on hand, never a
`CanonicalKnowledgeModel`, so this resolver matches what its real call
site actually has rather than manufacturing an unnecessary dependency.
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.domain.canon.canon import Canon

#: Bumped whenever this module's own normalization *shape* changes
#: (a new field read, a different fallback rule) -- not whenever a
#: Style Bible's own content changes. Mirrors
#: `artwork.prompt.PROMPT_BUILDER_VERSION`'s own reasoning, recorded
#: alongside `style_bible_id` wherever a resolved style flows into
#: provenance (see `artwork.prompt.ArtworkPrompt.style_version`).
STYLE_RESOLVER_VERSION = "1.0"


class StyleBibleResolutionError(Exception):
    """Raised when `style_bible_id` doesn't resolve to a real, CANON
    `StyleBible` entity with every governed field present -- a
    structural problem, never a vocabulary/semantic one (an
    unrecognized `rendering` value, an invalid hex color, ...), which
    is `StyleBibleValidator`'s job to flag as a WARNING instead. A
    Style Bible that's still being authored (missing a field) simply
    can't be resolved yet; that's not the same as it being wrong."""


@dataclass(frozen=True)
class ResolvedStyle:
    """One normalized, governed visual specification -- exactly what
    `artwork.prompt.build_portrait_prompt()`/`build_scene_prompt()`
    fold into a governed prompt's text when a caller opts in. Every
    field here traces directly to one `StyleBible` Canon field; this
    dataclass adds no computed/derived fields of its own beyond basic
    type normalization (strings stripped, palette flattened to a
    tuple, `target_age` split into two plain ints)."""

    style_bible_id: str
    name: str
    style_family: str
    color_palette_primary: tuple[str, ...]
    line_style: str
    lighting: str
    rendering: str
    camera: str
    humor: str | None = None
    target_age_min: int | None = None
    target_age_max: int | None = None
    version: str = STYLE_RESOLVER_VERSION


#: Every governed field `resolve_style_bible()` requires to be
#: non-empty before it will resolve at all -- mirrors
#: `REQUIRED_FIELDS_BY_TYPE["StyleBible"]` in
#: `numeria_forge.domain.canon.prefixes` (the single source of truth
#: for *entity-load-time* required fields); this tuple exists
#: separately only because this resolver can be called standalone,
#: outside a full Canon load/validate pass, and should give the same
#: honest "which field is missing" message either way.
_REQUIRED_GOVERNED_FIELDS: tuple[str, ...] = (
    "style_family",
    "line_style",
    "lighting",
    "rendering",
    "camera",
)


def resolve_style_bible(style_bible_id: str, *, canon: Canon) -> ResolvedStyle:
    """Resolve one `StyleBible` by id into a `ResolvedStyle`. Raises
    `StyleBibleResolutionError` if `style_bible_id` doesn't resolve to
    a `StyleBible` entity, that entity's `status` isn't `CANON` (same
    "only already-reviewed Canon feeds a governed prompt" gate
    `artwork.prompt` already applies to Characters/Scenes), or any
    governed field is missing/empty."""

    entity = canon.entities.get(style_bible_id)

    if entity is None or entity.type != "StyleBible":
        raise StyleBibleResolutionError(
            f"no StyleBible found with id '{style_bible_id}'"
        )

    if entity.get("status") != "CANON":
        raise StyleBibleResolutionError(
            f"StyleBible '{style_bible_id}' has status "
            f"{entity.get('status')!r}, not 'CANON' -- only an "
            "already-reviewed Style Bible can govern artwork "
            "generation."
        )

    values = {
        field_name: str(entity.get(field_name) or "").strip()
        for field_name in _REQUIRED_GOVERNED_FIELDS
    }
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise StyleBibleResolutionError(
            f"StyleBible '{style_bible_id}' is missing required governed "
            f"field(s): {', '.join(missing)}."
        )

    color_palette = entity.get("color_palette")
    primary = (
        color_palette.get("primary")
        if isinstance(color_palette, dict)
        else None
    )
    color_palette_primary = (
        tuple(str(color).strip() for color in primary if str(color).strip())
        if isinstance(primary, list)
        else ()
    )
    if not color_palette_primary:
        raise StyleBibleResolutionError(
            f"StyleBible '{style_bible_id}' has no `color_palette.primary` "
            "colors to resolve."
        )

    target_age = entity.get("target_age")
    target_age_min: int | None = None
    target_age_max: int | None = None
    if isinstance(target_age, dict):
        raw_min = target_age.get("min")
        raw_max = target_age.get("max")
        target_age_min = int(raw_min) if isinstance(raw_min, int) else None
        target_age_max = int(raw_max) if isinstance(raw_max, int) else None

    humor_raw = entity.get("humor")
    humor = str(humor_raw).strip() if humor_raw else None
    humor = humor or None

    return ResolvedStyle(
        style_bible_id=entity.id,
        name=str(entity.get("name") or entity.id),
        style_family=values["style_family"],
        color_palette_primary=color_palette_primary,
        line_style=values["line_style"],
        lighting=values["lighting"],
        rendering=values["rendering"],
        camera=values["camera"],
        humor=humor,
        target_age_min=target_age_min,
        target_age_max=target_age_max,
    )


def default_style_bible_id(canon: Canon) -> str | None:
    """The Foundation's one unambiguous default Style Bible id, or
    `None` if zero or more than one CANON `StyleBible` exists.
    Deliberately conservative rather than guessing: `artwork.pipeline.
    generate_take()` calls this when a caller doesn't name an explicit
    `style_bible_id`, and "more than one exists, pick one anyway"
    would silently make generation nondeterministic depending on
    Canon load order. A Foundation with more than one Style Bible must
    pass `style_bible_id` explicitly until a real "which one is
    active" config mechanism exists (out of scope for v1.1.0 -- see
    docs/architecture/ARTWORK_STYLE_BIBLE.md)."""

    candidates = tuple(
        entity
        for entity in canon.by_type("StyleBible")
        if entity.get("status") == "CANON"
    )
    if len(candidates) == 1:
        return candidates[0].id
    return None
