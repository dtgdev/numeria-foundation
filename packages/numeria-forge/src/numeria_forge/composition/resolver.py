"""`resolve_composition_bible()` -- turns one `CompositionBible` Canon
entity into a normalized, provider-agnostic `ResolvedCompositionBible`
value (v1.3.0 -- "Composition Bible Foundation"). Mirrors
`numeria_forge.style.resolver.resolve_style_bible()`'s own shape and
reasoning field-for-field: structural-only gate (entity exists,
correct type, `CANON` status, every governed field non-empty), no
provider-specific behavior whatsoever, deterministic, immutable
output. The one real difference from `resolve_style_bible()`: default
resolution here reads an explicit `is_default` governed field rather
than "exactly one CANON entity exists" -- `CompositionBible` is meant
to support multiple named compositions (e.g. a future "action scene"
Composition Bible alongside the default "storybook" one) coexisting in
one Foundation, only one of which is ever the *active* default at a
time (see `default_composition_bible_id()` below and
`CompositionBibleValidator`'s own `composition.multiple-defaults`
check for what flags "more than one").
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.domain.canon.canon import Canon

#: Bumped whenever this module's own normalization *shape* changes --
#: not whenever a Composition Bible's own content changes. Mirrors
#: `STYLE_RESOLVER_VERSION`/`APPEARANCE_RESOLVER_VERSION`'s own
#: reasoning, recorded alongside `composition_bible_id` wherever a
#: resolved composition flows into provenance (see
#: `artwork.prompt.ArtworkPrompt.composition_version`).
COMPOSITION_RESOLVER_VERSION = "1.0"


class CompositionResolutionError(Exception):
    """Raised when `composition_bible_id` doesn't resolve to a real,
    CANON `CompositionBible` entity with every governed field present
    -- a structural problem, never a vocabulary/semantic one (an
    unrecognized `camera_distance` value, an invalid depth-layer
    order, ...), which is `CompositionBibleValidator`'s job to flag as
    a WARNING instead. A Composition Bible that's still being authored
    (missing a field) simply can't be resolved yet; that's not the
    same as it being wrong."""


@dataclass(frozen=True)
class ResolvedCompositionBible:
    """One normalized, governed composition specification -- exactly
    what `artwork.prompt.build_portrait_prompt()`/`build_scene_prompt()`
    fold into a governed prompt's text when a caller opts in. Every
    field here traces directly to one `CompositionBible` Canon field;
    this dataclass adds no computed/derived fields of its own beyond
    basic type normalization (strings stripped, lists flattened to
    tuples). Contains no prompt text and no provider-specific
    behavior, per the v1.3.0 spec's own Core Design Principle."""

    composition_bible_id: str
    name: str
    camera_distance: str
    camera_angle: str
    subject_placement: str
    reading_direction: str
    focus_strategy: str
    background_complexity: str
    foreground_density: str
    negative_space: str
    visual_emphasis: str
    page_orientation: str
    text_safe_area: str
    horizon_position: str
    depth_layers: tuple[str, ...]
    target_use: tuple[str, ...]
    version: str = COMPOSITION_RESOLVER_VERSION


#: Every scalar governed field `resolve_composition_bible()` requires
#: to be non-empty before it will resolve at all -- mirrors
#: `REQUIRED_FIELDS_BY_TYPE["CompositionBible"]` in
#: `numeria_forge.domain.canon.prefixes` (minus `is_default`, which is
#: a boolean governance flag, not a composition-describing field, so
#: it's read directly rather than folded into this "must be a
#: non-empty string" list, and minus `depth_layers`/`target_use`,
#: which are lists, checked separately below).
_REQUIRED_SCALAR_FIELDS: tuple[str, ...] = (
    "camera_distance",
    "camera_angle",
    "subject_placement",
    "reading_direction",
    "focus_strategy",
    "background_complexity",
    "foreground_density",
    "negative_space",
    "visual_emphasis",
    "page_orientation",
    "text_safe_area",
    "horizon_position",
)


def resolve_composition_bible(
    composition_bible_id: str, *, canon: Canon
) -> ResolvedCompositionBible:
    """Resolve one `CompositionBible` by id into a
    `ResolvedCompositionBible`. Raises `CompositionResolutionError` if
    `composition_bible_id` doesn't resolve to a `CompositionBible`
    entity, that entity's `status` isn't `CANON` (same "only an
    already-reviewed Canon record feeds a governed prompt" gate
    `resolve_style_bible()`/`resolve_character_appearance()` already
    apply to their own entity types), or any governed field (the
    twelve scalar fields above, plus `depth_layers`/`target_use`) is
    missing/empty."""

    entity = canon.entities.get(composition_bible_id)

    if entity is None or entity.type != "CompositionBible":
        raise CompositionResolutionError(
            f"no CompositionBible found with id '{composition_bible_id}'"
        )

    if entity.get("status") != "CANON":
        raise CompositionResolutionError(
            f"CompositionBible '{composition_bible_id}' has status "
            f"{entity.get('status')!r}, not 'CANON' -- only an "
            "already-reviewed Composition Bible can govern artwork "
            "generation."
        )

    values = {
        field_name: str(entity.get(field_name) or "").strip()
        for field_name in _REQUIRED_SCALAR_FIELDS
    }
    missing = [name for name, value in values.items() if not value]

    depth_layers_raw = entity.get("depth_layers")
    depth_layers = (
        tuple(str(layer).strip() for layer in depth_layers_raw if str(layer).strip())
        if isinstance(depth_layers_raw, list)
        else ()
    )
    if not depth_layers:
        missing.append("depth_layers")

    target_use_raw = entity.get("target_use")
    target_use = (
        tuple(str(use).strip() for use in target_use_raw if str(use).strip())
        if isinstance(target_use_raw, list)
        else ()
    )
    if not target_use:
        missing.append("target_use")

    if missing:
        raise CompositionResolutionError(
            f"CompositionBible '{composition_bible_id}' is missing required "
            f"governed field(s): {', '.join(missing)}."
        )

    return ResolvedCompositionBible(
        composition_bible_id=entity.id,
        name=str(entity.get("name") or entity.id),
        camera_distance=values["camera_distance"],
        camera_angle=values["camera_angle"],
        subject_placement=values["subject_placement"],
        reading_direction=values["reading_direction"],
        focus_strategy=values["focus_strategy"],
        background_complexity=values["background_complexity"],
        foreground_density=values["foreground_density"],
        negative_space=values["negative_space"],
        visual_emphasis=values["visual_emphasis"],
        page_orientation=values["page_orientation"],
        text_safe_area=values["text_safe_area"],
        horizon_position=values["horizon_position"],
        depth_layers=depth_layers,
        target_use=target_use,
    )


def default_composition_bible_id(canon: Canon) -> str | None:
    """The Foundation's one unambiguous default Composition Bible id,
    or `None` if zero or more than one CANON `CompositionBible` has
    `is_default: true`. Mirrors `default_style_bible_id()`'s own
    conservative reasoning (never guess when ambiguous), reading an
    explicit `is_default` governed flag instead of "exactly one CANON
    entity exists" -- `CompositionBible` is designed to support
    multiple named, coexisting compositions, unlike `StyleBible`'s
    single-shared-technique model, so "how many exist" alone can't
    answer "which one is active"."""

    candidates = tuple(
        entity
        for entity in canon.by_type("CompositionBible")
        if entity.get("status") == "CANON" and entity.get("is_default") is True
    )
    if len(candidates) == 1:
        return candidates[0].id
    return None


def default_composition_bible_id_for_target_use(
    canon: Canon, target_use: str
) -> str | None:
    """Same as `default_composition_bible_id()`, additionally
    filtering to only a default whose own governed `target_use` list
    actually includes `target_use`. This is what
    `artwork.pipeline._resolve_optional_composition()` calls so an
    auto-resolved default that doesn't declare support for (say)
    `scene_illustration` is silently skipped -- never applied, never
    an error -- rather than folded into a prompt it was never governed
    for (the v1.3.0 spec's own "Unsupported target types do not
    receive composition accidentally" acceptance criterion). An
    *explicit* `composition_bible_id` that doesn't support the
    requested `target_use` is a different, louder case -- see that
    function's own docstring for why it raises instead."""

    resolved_id = default_composition_bible_id(canon)
    if resolved_id is None:
        return None

    entity = canon.entities.get(resolved_id)
    if entity is None:
        return None

    target_use_values = entity.get("target_use")
    if not isinstance(target_use_values, list) or target_use not in target_use_values:
        return None

    return resolved_id
