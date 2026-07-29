"""Request/response models for `/api/asset-management` (v0.98.0 --
"Production Asset Management Studio"). Read-mostly: every field here
is copied straight out of an `ArtworkTake`'s own Canon fields (see
`services/asset_management_service.py`'s own docstring on "Studio does
not synthesize values") -- this module exists to give that data a
stable, typed shape for the frontend, not to compute anything new.

`AssetSummary.status` is the one derived field in this whole module:
a single `"published" | "approved" | "rejected" | "draft"` string
folded from the take's own `published`/`approval_status` fields, since
those two booleans/strings are exactly what `numeria_forge.production.
parameters._target_status()` already documents as this Foundation's
one true definition of a take's lifecycle state -- restated here as an
enum-shaped field because a filter dropdown needs one clean value to
compare against, not a free-text sentence.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AssetSummary(BaseModel):
    id: str
    name: str
    artwork_id: str | None = None
    #: v1.6.7 -- "Asset Kind Badge". `"character"` when this take's
    #: `artwork.id` slot resolves to an `Artwork` entity, `"scene"`
    #: when it resolves to a `SceneArtwork` (v1.6.6 -- "Scene
    #: Illustration Generation"), `None` if the slot itself can't be
    #: resolved (a dangling pointer -- see `AssetSummary.artwork_id`'s
    #: own "read straight from Canon" convention). The one thing this
    #: Studio was missing before this release: a Character turnaround
    #: take and a Scene illustration take looked identical in every
    #: list/grid view.
    artwork_kind: str | None = None
    status: str
    approval_status: str
    published: bool
    provider_id: str | None = None
    provider_version: str | None = None
    model: str | None = None
    requested_at: str | None = None
    image: dict[str, Any] = Field(default_factory=dict)
    validation: dict[str, Any] = Field(default_factory=dict)
    #: The take's own `quality:` block (v1.4.0 -- "Artwork Quality
    #: Gate Foundation"), written by `evaluate()`/`evaluate_artwork_take()`
    #: -- `{}` when no Quality Profile has evaluated this take yet.
    #: Read straight from Canon, never recomputed here.
    quality: dict[str, Any] = Field(default_factory=dict)
    character_id: str | None = None
    character_name: str | None = None
    #: v1.6.7 -- populated instead of `character_id`/`character_name`
    #: when `artwork_kind == "scene"`: the Scene this SceneArtwork
    #: illustrates -- never both a Character and a Scene, since a take
    #: fulfills exactly one slot type.
    scene_id: str | None = None
    scene_name: str | None = None
    book_id: str | None = None
    production_id: str | None = None


class AssetDetail(AssetSummary):
    #: The take's full, unfiltered `generation:` block -- includes
    #: `generation_params`, `prompt`, `prompt_version`, and (v0.97.0)
    #: `provider_metadata` (external request id, checksums, revised
    #: prompt, request parameters) when a real provider produced it.
    #: Any field absent here is simply absent from Canon -- the
    #: frontend renders "Not available" for a missing key, this model
    #: never fabricates one.
    generation: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class ArtworkVersionHistory(BaseModel):
    artwork_id: str
    published_take_id: str | None = None
    takes: list[AssetSummary] = Field(default_factory=list)


class AssetCompareResponse(BaseModel):
    take_a: AssetDetail
    take_b: AssetDetail


class MissingAssetGroup(BaseModel):
    kind: str
    label: str
    total_targets: int
    missing_count: int
    missing_items: list[dict[str, str]] = Field(default_factory=list)


class ProductionDashboardResponse(BaseModel):
    production_id: str
    name: str
    #: Straight from `resolve_production()` (v0.85.0) -- this module
    #: performs no independent completeness calculation of its own.
    overall_percent: int
    overall_ready: bool
    total_assets: int
    published_assets: int
    pending_assets: int
    rejected_assets: int
    missing: list[MissingAssetGroup] = Field(default_factory=list)


class ProductionAssetsResponse(BaseModel):
    production_id: str
    #: Raw `ProductionAsset` entity data (v0.94.0/v0.95.0), passed
    #: through from `numeria_forge.production.assets.list_assets()`
    #: unmodified -- covers every asset kind that module already
    #: records (artwork-take-output, voice-take-output, reel-export,
    #: ...), not only artwork.
    assets: list[dict[str, Any]] = Field(default_factory=list)
