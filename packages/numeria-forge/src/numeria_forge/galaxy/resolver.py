"""Read-only resolution for `Galaxy` Canon entities (v3.1.0 -- "Task
2: Galaxy Canon System"). See `numeria_forge.galaxy`'s own module
docstring for the split between this module and `workflow`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity

#: The PRD's own three "exploration states" ("Every galaxy exists in
#: one of three exploration states"). Deliberately *not* the same
#: string set as the entity's own governance `status` (DRAFT/
#: APPROVED/PUBLISHED) -- exploration state is about how much real
#: Character content lives *in* a galaxy, status is about whether the
#: Galaxy record itself has been reviewed. A PUBLISHED galaxy can
#: still be Unexplored (no Character has been assigned to it yet);
#: this is not a contradiction, it's the whole point of having both.
ExplorationState = Literal["active", "emerging", "unexplored"]

GOVERNED_FIELDS: tuple[str, ...] = (
    "slug",
    "name",
    "display_name",
    "description",
    "branch",
    "visual_identity",
    "camera_anchor",
    "default_zoom",
    "created",
    "constellations",
    "future_expansion",
)


class GalaxyResolutionError(Exception):
    """Raised by `resolve_galaxy()` on a *structural* problem: no
    Galaxy with that slug exists, or it isn't `status: PUBLISHED` yet
    -- mirrors `CompositionResolutionError`'s own "usable mid-
    authoring, strict for downstream consumers" contract."""


@dataclass(frozen=True)
class ResolvedGalaxy:
    """Every field a downstream consumer (Cosmos rendering, a future
    Story/Scene galaxy-assignment feature, ...) would need, resolved
    from a `status: PUBLISHED` Galaxy record. Field-for-field the
    PRD's own "Canon Fields" list, plus the computed
    `exploration_state` (not stored -- always computed fresh from the
    live Character roster, see `compute_exploration_state()` below)."""

    galaxy_id: str
    slug: str
    name: str
    display_name: str
    description: str
    branch: str
    primary_color: str
    secondary_color: str
    camera_anchor_x: float
    camera_anchor_y: float
    default_zoom: float
    created: str
    constellations: tuple[str, ...]
    future_expansion: tuple[str, ...]
    exploration_state: ExplorationState
    version: str


@dataclass(frozen=True)
class GalaxySummary:
    """A lighter-weight view of *every* Galaxy regardless of status
    (DRAFT/APPROVED/PUBLISHED) -- what the Studio's own browse/author
    list needs, as distinct from `resolve_galaxy()`'s strict
    published-only contract. Mirrors `CompositionBibleSummary`'s own
    "list everything, resolve only the governed ones" split."""

    galaxy_id: str
    slug: str
    name: str
    display_name: str
    status: str
    exploration_state: ExplorationState
    version: str


def _find_by_slug(canon: Canon, slug: str) -> tuple[CanonEntity, ...]:
    return tuple(
        entity
        for entity in canon.by_type("Galaxy")
        if str(entity.data.get("slug") or "") == slug
    )


def compute_exploration_state(slug: str, *, canon: Canon) -> ExplorationState:
    """"Active: contains published heroes. Emerging: contains draft
    Canon. Unexplored: no heroes." (PRD, "Galaxy Status"). Computed
    fresh from the real `Character` roster's own `galaxy` field (added
    to every existing Character in this same release, mirroring --
    never reassigning -- the frontend's pre-existing
    `IDENTITY_BY_CHARACTER_ID` galaxy assignments), never stored on
    the Galaxy record itself, so it's never possible for a Galaxy's
    stored exploration state to drift out of sync with its actual
    roster.

    Every real Character today is `status: CANON`, so "emerging" is
    correct-but-currently-unexercised against real data -- the same
    honest situation `character_dna_service._find_studio_dna_id()`'s
    own "more than one match only happens mid-revision" branch was in
    before a real multi-revision case existed. The logic is still
    real and will fire the moment a DRAFT Character is ever assigned
    to a galaxy.
    """

    characters = tuple(
        entity for entity in canon.by_type("Character") if entity.data.get("galaxy") == slug
    )
    if not characters:
        return "unexplored"
    if any(entity.data.get("status") == "CANON" for entity in characters):
        return "active"
    return "emerging"


def _visual_identity(data: dict[str, Any]) -> tuple[str, str]:
    visual = data.get("visual_identity")
    if not isinstance(visual, dict):
        return "", ""
    return (
        str(visual.get("primary_color") or ""),
        str(visual.get("secondary_color") or ""),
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


def resolve_galaxy(slug: str, *, canon: Canon) -> ResolvedGalaxy:
    """Resolve the `status: PUBLISHED` Galaxy identified by `slug`.
    Raises `GalaxyResolutionError` if no Galaxy with that slug exists,
    or if the only match(es) are still DRAFT/APPROVED -- mirrors every
    other Bible resolver's "CANON/PUBLISHED-only" downstream-
    consumption contract in this codebase (`resolve_composition_
    bible()`, `resolve_character_appearance()`, ...).
    """

    candidates = _find_by_slug(canon, slug)
    published = tuple(entity for entity in candidates if entity.data.get("status") == "PUBLISHED")

    if not published:
        if candidates:
            raise GalaxyResolutionError(
                f"Galaxy '{slug}' exists but has no PUBLISHED record "
                f"(found status: {candidates[0].data.get('status')!r})"
            )
        raise GalaxyResolutionError(f"No Galaxy found with slug '{slug}'")

    entity = published[0]
    data = entity.data
    primary_color, secondary_color = _visual_identity(data)
    anchor_x, anchor_y = _camera_anchor(data)

    return ResolvedGalaxy(
        galaxy_id=entity.id,
        slug=slug,
        name=str(data.get("name") or ""),
        display_name=str(data.get("display_name") or ""),
        description=str(data.get("description") or ""),
        branch=str(data.get("branch") or ""),
        primary_color=primary_color,
        secondary_color=secondary_color,
        camera_anchor_x=anchor_x,
        camera_anchor_y=anchor_y,
        default_zoom=float(data.get("default_zoom") or 1.0),
        created=str(data.get("created") or ""),
        constellations=_string_list(data, "constellations"),
        future_expansion=_string_list(data, "future_expansion"),
        exploration_state=compute_exploration_state(slug, canon=canon),
        version=str(data.get("version") or ""),
    )


def list_galaxy_summaries(*, canon: Canon) -> tuple[GalaxySummary, ...]:
    """Every Galaxy record regardless of status -- the Studio's own
    browse/author list, as distinct from `resolve_galaxy()`'s strict
    published-only contract. Sorted by `slug` for a stable, readable
    listing order (not insertion/id order, which is an authoring
    artifact, not a meaningful sequence for galaxies)."""

    summaries = []
    for entity in canon.by_type("Galaxy"):
        slug = str(entity.data.get("slug") or "")
        summaries.append(
            GalaxySummary(
                galaxy_id=entity.id,
                slug=slug,
                name=str(entity.data.get("name") or ""),
                display_name=str(entity.data.get("display_name") or ""),
                status=str(entity.data.get("status") or ""),
                exploration_state=compute_exploration_state(slug, canon=canon),
                version=str(entity.data.get("version") or ""),
            )
        )
    return tuple(sorted(summaries, key=lambda summary: summary.slug))
