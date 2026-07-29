"""Backend for `/api/asset-management` (v0.98.0 -- "Production Asset
Management Studio").

v0.97.0 completed the ability to generate a production asset through
an interchangeable provider; this release shifts focus from
generation to lifecycle management -- browsing, inspecting, comparing,
and filtering every `ArtworkTake` a Production has accumulated, plus a
Production-level missing-asset dashboard. Per spec: "Studio visualizes
Canon" -- every field this module returns is read straight off an
`ArtworkTake`'s (or `Production`'s) own Canon data, or computed by an
*existing* resolver this Foundation already ships
(`resolve_production()`, `list_eligible_targets()`,
`production.assets.list_assets()`). Nothing here recomputes readiness,
re-derives take status, or invents a second definition of "published"
-- see each function's own docstring for exactly which existing
computation it reuses.

Mutating actions (approve/reject/publish/regenerate) are deliberately
**not** implemented in this module -- the spec is explicit that
"Actions... should call existing backend APIs. No business logic
should move into Studio." The Asset Management Studio's frontend calls
`/api/artwork-authoring/artwork-takes/{id}/approve` etc. directly
(v0.65.0/v0.67.0), the same action endpoints `ArtworkAuthoringPanel`
already uses; this module is read-only end to end.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from numeria_forge.artwork import pipeline as artwork_pipeline
from numeria_forge.books import find_book_ids_for_scene
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.knowledge import CanonicalKnowledgeModel
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.production import ProductionResolutionError, resolve_production
from numeria_forge.production.assets import list_assets as list_production_assets
from numeria_forge.production.parameters import list_eligible_targets

from app.core import repository_root
from app.models.asset_management import (
    ArtworkVersionHistory,
    AssetCompareResponse,
    AssetDetail,
    AssetSummary,
    MissingAssetGroup,
    ProductionAssetsResponse,
    ProductionDashboardResponse,
)

ARTWORK_TAKE_TYPE = "ArtworkTake"


class AssetNotFoundError(LookupError):
    """No `ArtworkTake` exists with the requested id."""


class ArtworkNotFoundError(LookupError):
    """No `Artwork` exists with the requested id."""


class ProductionNotFoundError(LookupError):
    """No `Production` exists with the requested id."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _reels_root() -> Path:
    return repository_root() / "build" / "reels"


def _music_root() -> Path:
    return repository_root() / "music"


def _status(take: CanonEntity) -> str:
    """The one derived field this module computes -- see this
    module's own docstring and `app/models/asset_management.py`'s
    `AssetSummary.status` docstring: folds `published`/`approval_status`
    into one of `"published" | "approved" | "rejected" | "draft"`."""

    if take.get("published"):
        return "published"
    approval = take.get("approval_status")
    if approval in ("approved", "rejected"):
        return str(approval)
    return "draft"


class _AssetContext:
    """Per-request memoized Character/Book/Production resolution for
    `ArtworkTake` entities -- built once per request and shared across
    every take being summarized, so listing hundreds of takes stays
    O(unique Productions) for the expensive part, never re-walking the
    graph once per row.

    Production scoping reuses `numeria_forge.production.parameters.
    list_eligible_targets("artwork.generate", ...)` verbatim -- the
    exact same "which Artwork belongs to which Production" computation
    the Targeted Actions Studio (v0.92.0/v0.93.1) and `forge production`
    already rely on, so this module can never disagree with them about
    which Artwork is in scope for a Production. `Character`/`book_id`
    resolution reads direct Canon pointer fields
    (`Artwork.character.id`, `Production.book.id`) -- no relationship
    traversal needed for either.

    Not resolved here: which *Story* an Artwork's illustration belongs
    to. No existing resolver in this Foundation exposes that scope
    (`list_eligible_targets()` only covers portrait `Artwork`, not
    `SceneArtwork` page illustrations, since no parameterized action is
    registered for `SceneArtwork`), and inventing one would itself be
    the "duplicate computation" the spec asks this release to avoid --
    `character_id`/`book_id`/`production_id` are resolved; a Story
    filter is intentionally not offered in this release."""

    def __init__(self, query: KnowledgeQuery) -> None:
        self.query = query
        self._artwork_to_production: dict[str, str] | None = None
        self._production_book: dict[str, str] = {}

    def _artwork_production_map(self) -> dict[str, str]:
        if self._artwork_to_production is not None:
            return self._artwork_to_production

        mapping: dict[str, str] = {}
        for production in self.query.entities_of_type("Production"):
            book_id = (production.get("book") or {}).get("id")
            if book_id:
                self._production_book[production.id] = str(book_id)
            try:
                targets = list_eligible_targets(
                    "artwork.generate", production.id, self.query
                )
            except Exception:  # noqa: BLE001 -- one malformed Production must never break resolution for every other one.
                continue
            for target in targets:
                mapping[target.id] = production.id

        self._artwork_to_production = mapping
        return mapping

    def resolve(self, take: CanonEntity) -> dict[str, str | None]:
        artwork_id = (take.get("artwork") or {}).get("id")
        artwork_kind: str | None = None
        character_id: str | None = None
        character_name: str | None = None
        scene_id: str | None = None
        scene_name: str | None = None
        production_id: str | None = None
        book_id: str | None = None

        if artwork_id:
            artwork_ref = self.query.get(artwork_id)

            # v1.6.7 -- "Asset Kind Badge". The one thing every take in
            # this Studio was missing: which *kind* of slot it fulfills.
            # A take's own `artwork.id` pointer resolves to exactly one
            # of the two slot entity types this Foundation ships
            # (`Artwork` -- character portraits/turnarounds/etc., or
            # `SceneArtwork` -- v0.70.0's Book-page illustrations, see
            # v1.6.6's own Scene Illustration Generation Mode). Reading
            # `artwork_ref.type` directly is the same discriminator
            # `numeria_forge.artwork.pipeline.generate_take()` vs.
            # `generate_scene_take()` already split on -- restated here
            # as a Studio-facing label, never a new classification.
            if artwork_ref is not None and artwork_ref.type == "Artwork":
                artwork_kind = "character"

                pointer_id = (artwork_ref.get("character") or {}).get("id")
                if pointer_id:
                    character_id = str(pointer_id)
                    character = self.query.get(character_id)
                    if character is not None:
                        character_name = str(character.get("name") or character_id)

                production_id = self._artwork_production_map().get(artwork_id)
                if production_id:
                    book_id = self._production_book.get(production_id)

            elif artwork_ref is not None and artwork_ref.type == "SceneArtwork":
                artwork_kind = "scene"

                pointer_id = (artwork_ref.get("scene") or {}).get("id")
                if pointer_id:
                    scene_id = str(pointer_id)
                    scene = self.query.get(scene_id)
                    if scene is not None:
                        scene_name = str(scene.get("name") or scene_id)

                    # v1.6.6's own `find_book_ids_for_scene()` -- the
                    # Scene counterpart to the portrait-`Artwork` ->
                    # Production -> Book chain above. No parameterized
                    # `artwork.generate` action covers `SceneArtwork`
                    # (see this class's own docstring), so
                    # `production_id` stays unresolved for a Scene
                    # take, but `book_id` no longer has to.
                    book_ids = find_book_ids_for_scene(scene_id, self.query)
                    if book_ids:
                        book_id = book_ids[0]

        return {
            "artwork_id": artwork_id,
            "artwork_kind": artwork_kind,
            "character_id": character_id,
            "character_name": character_name,
            "scene_id": scene_id,
            "scene_name": scene_name,
            "production_id": production_id,
            "book_id": book_id,
        }


def _to_summary(take: CanonEntity, context: _AssetContext) -> AssetSummary:
    resolved = context.resolve(take)
    generation = take.get("generation") or {}
    provider_metadata = generation.get("provider_metadata") or {}

    return AssetSummary(
        id=take.id,
        name=str(take.get("name") or take.id),
        artwork_id=resolved["artwork_id"],
        status=_status(take),
        approval_status=str(take.get("approval_status") or "draft"),
        published=bool(take.get("published")),
        provider_id=generation.get("provider_id"),
        provider_version=generation.get("provider_version"),
        model=provider_metadata.get("model"),
        requested_at=generation.get("requested_at"),
        image=take.get("image") or {},
        validation=take.get("validation") or {},
        quality=take.get("quality") or {},
        artwork_kind=resolved["artwork_kind"],
        character_id=resolved["character_id"],
        character_name=resolved["character_name"],
        scene_id=resolved["scene_id"],
        scene_name=resolved["scene_name"],
        book_id=resolved["book_id"],
        production_id=resolved["production_id"],
    )


def _to_detail(take: CanonEntity, context: _AssetContext) -> AssetDetail:
    summary = _to_summary(take, context)
    return AssetDetail(
        **summary.model_dump(),
        generation=take.get("generation") or {},
        notes=str(take.get("notes") or ""),
    )


def _build_query() -> KnowledgeQuery:
    return CanonicalKnowledgeModel.build_from_root(_knowledge_root()).query


def list_artwork_takes(
    *,
    status: str | None = None,
    provider_id: str | None = None,
    model: str | None = None,
    artwork_kind: str | None = None,
    character_id: str | None = None,
    book_id: str | None = None,
    production_id: str | None = None,
) -> list[AssetSummary]:
    """Every `ArtworkTake` in the Canon (`query.entities_of_type(
    "ArtworkTake")`, the whole-Canon list `artwork_authoring_service`
    itself has no equivalent of -- that service only lists takes
    scoped to one `Artwork`), optionally filtered. Filters combine with
    AND; an unset filter matches everything. Deterministic: sorted by
    take id.

    `artwork_kind` (v1.6.7 -- "Asset Kind Badge") filters on
    `AssetSummary.artwork_kind` ("character" | "scene") -- the same
    filter shape every other column here already has, so a producer
    who only wants to review Scene Illustration takes can narrow the
    list the same way they'd narrow by provider or status."""

    query = _build_query()
    context = _AssetContext(query)

    summaries = [
        _to_summary(take, context) for take in query.entities_of_type(ARTWORK_TAKE_TYPE)
    ]

    def keep(asset: AssetSummary) -> bool:
        if status is not None and asset.status != status:
            return False
        if provider_id is not None and asset.provider_id != provider_id:
            return False
        if model is not None and asset.model != model:
            return False
        if artwork_kind is not None and asset.artwork_kind != artwork_kind:
            return False
        if character_id is not None and asset.character_id != character_id:
            return False
        if book_id is not None and asset.book_id != book_id:
            return False
        if production_id is not None and asset.production_id != production_id:
            return False
        return True

    return sorted((asset for asset in summaries if keep(asset)), key=lambda asset: asset.id)


def get_artwork_take(take_id: str) -> AssetDetail:
    query = _build_query()
    take = query.get(take_id)
    if take is None or take.type != ARTWORK_TAKE_TYPE:
        raise AssetNotFoundError(f"no ArtworkTake found with id '{take_id}'")

    return _to_detail(take, _AssetContext(query))


def get_artwork_history(artwork_id: str) -> ArtworkVersionHistory:
    """Every take belonging to one `Artwork`, chronological -- calls
    the same `artwork.pipeline.list_takes()` `forge artwork list` and
    `ArtworkAuthoringService.get_artwork_detail()` already call, so
    "version history" can never disagree between the CLI, the existing
    Authoring panel, and this new Studio about which takes exist or
    what order they're in."""

    try:
        takes = artwork_pipeline.list_takes(
            knowledge_root=_knowledge_root(), artwork_id=artwork_id
        )
    except artwork_pipeline.ArtworkPipelineError as error:
        raise ArtworkNotFoundError(str(error)) from error

    query = _build_query()
    context = _AssetContext(query)
    summaries = [_to_summary(take, context) for take in takes]
    published = next((asset.id for asset in summaries if asset.published), None)

    return ArtworkVersionHistory(
        artwork_id=artwork_id, published_take_id=published, takes=summaries
    )


def compare_takes(take_a: str, take_b: str) -> AssetCompareResponse:
    """Read-only, side-by-side. No pixel diff, no AI analysis, per
    spec -- both takes' already-computed metadata is simply returned
    together so the frontend can render them next to each other."""

    query = _build_query()
    context = _AssetContext(query)

    def _get(take_id: str) -> AssetDetail:
        take = query.get(take_id)
        if take is None or take.type != ARTWORK_TAKE_TYPE:
            raise AssetNotFoundError(f"no ArtworkTake found with id '{take_id}'")
        return _to_detail(take, context)

    return AssetCompareResponse(take_a=_get(take_a), take_b=_get(take_b))


def get_production_assets(production_id: str) -> ProductionAssetsResponse:
    """Every `ProductionAsset` recorded for `production_id`
    (v0.94.0/v0.95.0) -- calls `numeria_forge.production.assets.
    list_assets()` directly and returns its entities' raw data
    unmodified. Covers every asset kind that module already records
    (artwork-take-output, voice-take-output, reel-export, ...), not
    only artwork."""

    query = _build_query()
    production = query.get(production_id)
    if production is None or production.type != "Production":
        raise ProductionNotFoundError(f"no Production found with id '{production_id}'")

    assets = list_production_assets(_knowledge_root(), production_id=production_id)
    return ProductionAssetsResponse(
        production_id=production_id, assets=[dict(asset.data) for asset in assets]
    )


def get_production_dashboard(production_id: str) -> ProductionDashboardResponse:
    """The Missing Asset Dashboard. `overall_percent`/`overall_ready`
    come straight from `resolve_production()` (v0.85.0) -- the exact
    same Story/Artwork/Voice/Animation Timeline rollup Production
    Studio's own dashboard already shows, not a second completeness
    calculation. `missing.artwork` reuses `list_eligible_targets(
    "artwork.generate", ...)` (v0.92.0) -- the Production's own
    portrait-`Artwork` scope -- cross-referenced against
    `list_artwork_takes()`'s already-computed `published` status to
    find which targets have no published take yet. Intentionally does
    not compute a "Book pages needing artwork" group -- see
    `_AssetContext`'s own docstring on why `SceneArtwork` scope isn't
    resolvable from any existing API without inventing new business
    logic this release is scoped to avoid."""

    query = _build_query()
    production = query.get(production_id)
    if production is None or production.type != "Production":
        raise ProductionNotFoundError(f"no Production found with id '{production_id}'")

    try:
        resolved = resolve_production(
            production_id,
            query=query,
            compiled_root=_reels_root(),
            music_root=_music_root(),
        )
    except ProductionResolutionError as error:
        raise ProductionNotFoundError(str(error)) from error

    production_takes = list_artwork_takes(production_id=production_id)
    total_assets = len(production_takes)
    published_assets = sum(1 for asset in production_takes if asset.status == "published")
    rejected_assets = sum(1 for asset in production_takes if asset.status == "rejected")
    pending_assets = total_assets - published_assets - rejected_assets

    artwork_targets = list_eligible_targets("artwork.generate", production_id, query)
    published_artwork_ids = {
        asset.artwork_id for asset in production_takes if asset.status == "published"
    }
    missing_items = [
        {"id": target.id, "label": target.label}
        for target in artwork_targets
        if target.id not in published_artwork_ids
    ]

    missing = [
        MissingAssetGroup(
            kind="artwork",
            label="Characters missing a published portrait",
            total_targets=len(artwork_targets),
            missing_count=len(missing_items),
            missing_items=missing_items,
        )
    ]

    return ProductionDashboardResponse(
        production_id=resolved.production_id,
        name=resolved.name,
        overall_percent=resolved.overall_percent,
        overall_ready=resolved.overall_ready,
        total_assets=total_assets,
        published_assets=published_assets,
        pending_assets=pending_assets,
        rejected_assets=rejected_assets,
        missing=missing,
    )
