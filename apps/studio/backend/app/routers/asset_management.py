"""`/api/asset-management` (v0.98.0 -- "Production Asset Management
Studio"). Every route here is `GET` -- read-only, per spec. Mutating
actions (approve/reject/publish/regenerate) are **not** defined here;
the Asset Management Studio's frontend calls the existing
`/api/artwork-authoring/...` action endpoints directly (v0.65.0/
v0.67.0) rather than this module wrapping or duplicating them.

    GET /api/asset-management/artwork-takes
        -- every ArtworkTake in the Canon, optionally filtered by
           status/provider_id/model/artwork_kind/character_id/book_id/
           production_id. `artwork_kind` (v1.6.7) is "character" |
           "scene".

    GET /api/asset-management/artwork-takes/{take_id}
        -- one take's full detail, including its raw `generation:`
           block (provider_metadata included, when present).

    GET /api/asset-management/artwork/{artwork_id}/history
        -- every take belonging to one Artwork, chronological.

    GET /api/asset-management/compare?take_a=...&take_b=...
        -- both takes' full detail, side by side. Read-only, no
           pixel diff.

    GET /api/asset-management/production/{production_id}/assets
        -- every ProductionAsset recorded for this Production
           (v0.94.0/v0.95.0), raw.

    GET /api/asset-management/production/{production_id}/dashboard
        -- overall_percent/overall_ready from resolve_production()
           (v0.85.0), asset counts, and missing-artwork targets from
           list_eligible_targets() (v0.92.0). No independent
           completeness calculation.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from app.models.asset_management import (
    ArtworkVersionHistory,
    AssetCompareResponse,
    AssetDetail,
    AssetSummary,
    ProductionAssetsResponse,
    ProductionDashboardResponse,
)
from app.services.asset_management_service import (
    ArtworkNotFoundError,
    AssetNotFoundError,
    ProductionNotFoundError,
    compare_takes,
    get_artwork_history,
    get_artwork_take,
    get_production_assets,
    get_production_dashboard,
    list_artwork_takes,
)

router = APIRouter(prefix="/api/asset-management", tags=["asset-management"])


@router.get("/artwork-takes", response_model=list[AssetSummary])
def list_artwork_takes_endpoint(
    status_filter: str | None = Query(default=None, alias="status"),
    provider_id: str | None = Query(default=None),
    model: str | None = Query(default=None),
    artwork_kind: str | None = Query(default=None),
    character_id: str | None = Query(default=None),
    book_id: str | None = Query(default=None),
    production_id: str | None = Query(default=None),
) -> list[AssetSummary]:
    return list_artwork_takes(
        status=status_filter,
        provider_id=provider_id,
        model=model,
        artwork_kind=artwork_kind,
        character_id=character_id,
        book_id=book_id,
        production_id=production_id,
    )


@router.get("/artwork-takes/{take_id}", response_model=AssetDetail)
def get_artwork_take_endpoint(take_id: str) -> AssetDetail:
    try:
        return get_artwork_take(take_id)
    except AssetNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


@router.get("/artwork/{artwork_id}/history", response_model=ArtworkVersionHistory)
def get_artwork_history_endpoint(artwork_id: str) -> ArtworkVersionHistory:
    try:
        return get_artwork_history(artwork_id)
    except ArtworkNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


@router.get("/compare", response_model=AssetCompareResponse)
def compare_takes_endpoint(take_a: str, take_b: str) -> AssetCompareResponse:
    try:
        return compare_takes(take_a, take_b)
    except AssetNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


@router.get(
    "/production/{production_id}/assets", response_model=ProductionAssetsResponse
)
def get_production_assets_endpoint(production_id: str) -> ProductionAssetsResponse:
    try:
        return get_production_assets(production_id)
    except ProductionNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


@router.get(
    "/production/{production_id}/dashboard",
    response_model=ProductionDashboardResponse,
)
def get_production_dashboard_endpoint(production_id: str) -> ProductionDashboardResponse:
    try:
        return get_production_dashboard(production_id)
    except ProductionNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error
