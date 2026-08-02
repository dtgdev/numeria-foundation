"""Read-only resolution for `Constellation` Canon entities (v3.2.0 --
"Task 3: Constellation Framework"). See `numeria_forge.constellation`'s
own module docstring for the split between this module and
`workflow`, and for the three-way "constellation" disambiguation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity

GOVERNED_FIELDS: tuple[str, ...] = (
    "slug",
    "galaxy",
    "name",
    "display_name",
    "description",
    "camera_anchor",
    "created",
    "themes",
)


class ConstellationResolutionError(Exception):
    """Raised by `resolve_constellation()` on a *structural* problem:
    no Constellation with that slug exists, or it isn't `status:
    PUBLISHED` yet -- mirrors `GalaxyResolutionError`'s own "usable
    mid-authoring, strict for downstream consumers" contract."""


@dataclass(frozen=True)
class ResolvedConstellation:
    """Every field a downstream consumer (a future Cosmos
    click-to-travel feature, Search, curriculum navigation, ...)
    would need, resolved from a `status: PUBLISHED` Constellation
    record. Field-for-field this module's own `GOVERNED_FIELDS`, plus
    the parent Galaxy's own slug for convenience."""

    constellation_id: str
    slug: str
    galaxy: str
    name: str
    display_name: str
    description: str
    camera_anchor_x: float
    camera_anchor_y: float
    created: str
    themes: tuple[str, ...]
    version: str


@dataclass(frozen=True)
class ConstellationSummary:
    """A lighter-weight view of *every* Constellation regardless of
    status -- what the Studio's own browse/author list needs, and
    what `list_constellation_summaries(galaxy=...)` uses as the live,
    computed "which constellations does this galaxy have" answer --
    never a list stored and trusted on the Galaxy record itself,
    mirroring `compute_exploration_state()`'s own "always recomputed,
    never cached on the parent" reasoning from v3.1.0."""

    constellation_id: str
    slug: str
    galaxy: str
    name: str
    display_name: str
    status: str
    version: str
    #: v3.3.0 -- "Task 4: Cosmos Expansion and Navigation". Carried
    #: straight through from the entity's own `camera_anchor` (0.0/0.0
    #: fallback for a record that hasn't set one yet, same convention
    #: `_camera_anchor()` already uses for `ResolvedConstellation`) so
    #: the Studio's in-Cosmos search can travel Universe -> Galaxy ->
    #: Constellation -> Hero without a second round-trip to
    #: `resolve_constellation()`'s published-only detail lookup.
    camera_anchor_x: float
    camera_anchor_y: float


def _find_by_slug(canon: Canon, slug: str) -> tuple[CanonEntity, ...]:
    return tuple(
        entity
        for entity in canon.by_type("Constellation")
        if str(entity.data.get("slug") or "") == slug
    )


def _camera_anchor(data: dict[str, Any]) -> tuple[float, float]:
    anchor = data.get("camera_anchor")
    if not isinstance(anchor, dict):
        return 0.0, 0.0
    try:
        return float(anchor.get("x", 0.0)), float(anchor.get("y", 0.0))
    except (TypeError, ValueError):
        return 0.0, 0.0


def _string_list(data: dict[str, Any], key: str) -> tuple[str, ...]:
    value = data.get(key)
    if not isinstance(value, list):
        return ()
    return tuple(str(item) for item in value)


def resolve_constellation(slug: str, *, canon: Canon) -> ResolvedConstellation:
    """Resolve the `status: PUBLISHED` Constellation identified by
    `slug`. Raises `ConstellationResolutionError` if no Constellation
    with that slug exists, or if the only match(es) are still
    DRAFT/APPROVED."""

    candidates = _find_by_slug(canon, slug)
    published = tuple(entity for entity in candidates if entity.data.get("status") == "PUBLISHED")

    if not published:
        if candidates:
            raise ConstellationResolutionError(
                f"Constellation '{slug}' exists but has no PUBLISHED record "
                f"(found status: {candidates[0].data.get('status')!r})"
            )
        raise ConstellationResolutionError(f"No Constellation found with slug '{slug}'")

    entity = published[0]
    data = entity.data
    anchor_x, anchor_y = _camera_anchor(data)

    return ResolvedConstellation(
        constellation_id=entity.id,
        slug=slug,
        galaxy=str(data.get("galaxy") or ""),
        name=str(data.get("name") or ""),
        display_name=str(data.get("display_name") or ""),
        description=str(data.get("description") or ""),
        camera_anchor_x=anchor_x,
        camera_anchor_y=anchor_y,
        created=str(data.get("created") or ""),
        themes=_string_list(data, "themes"),
        version=str(data.get("version") or ""),
    )


def list_constellation_summaries(
    *, canon: Canon, galaxy: str | None = None
) -> tuple[ConstellationSummary, ...]:
    """Every Constellation record regardless of status, optionally
    filtered to one parent galaxy (`galaxy` = the Galaxy's own
    `slug`, e.g. `"calculus"`). This -- not any field on the Galaxy
    record -- is the live, authoritative "which constellations does
    this galaxy have" answer. Sorted by `slug` for a stable listing
    order, mirroring `list_galaxy_summaries()`'s own convention."""

    summaries = []
    for entity in canon.by_type("Constellation"):
        entity_galaxy = str(entity.data.get("galaxy") or "")
        if galaxy is not None and entity_galaxy != galaxy:
            continue
        anchor_x, anchor_y = _camera_anchor(entity.data)
        summaries.append(
            ConstellationSummary(
                constellation_id=entity.id,
                slug=str(entity.data.get("slug") or ""),
                galaxy=entity_galaxy,
                name=str(entity.data.get("name") or ""),
                display_name=str(entity.data.get("display_name") or ""),
                status=str(entity.data.get("status") or ""),
                version=str(entity.data.get("version") or ""),
                camera_anchor_x=anchor_x,
                camera_anchor_y=anchor_y,
            )
        )
    return tuple(sorted(summaries, key=lambda summary: summary.slug))
