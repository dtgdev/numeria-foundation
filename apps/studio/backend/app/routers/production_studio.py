"""`/api/production-studio` (v0.85.0 -- "Production Foundation").

    POST /api/production-studio/books/{book_id}/productions
        -- author a new Production rooted at this Book + the formal
           HAS_PRODUCTION edge.

    GET /api/production-studio/productions/{production_id}/status
        -- resolve the Production's Story/Artwork/Voice/Animation
           Timeline: each stage's state and diagnostics, plus overall
           readiness/percent. Read-only -- generates nothing.

    GET /api/production-studio/productions/{production_id}/plan
        -- calculate the valid next actions (v0.86.0, "Producer
           Planning Foundation"): a recommended next action, what's
           already available, and what's blocked and why. Read-only,
           deterministic -- no AI, no execution.

Deliberately no GET for a Production's own authored fields -- already
fully visible client-side through the entity graph `useStudio()`
loads once for the whole app (see `app/models/production_studio.py`'s
docstring).

v5.0.0 ("Production Pipeline") adds:

    GET /api/production-studio/books/{book_id}/department-progress
        -- Scene-native Story/Artwork/Voice progress for a Book,
           working for *any* Book shape (picture-book or Story-
           Architect manuscript). Read-only.

    GET /api/production-studio/productions/{production_id}/release-readiness
        -- the Release Ceremony's four gates, evaluated fresh.
           Read-only, generates nothing.

    POST /api/production-studio/productions/{production_id}/release
        -- the Release Ceremony's governed write: records a
           `release`/`release_history` entry on the Production if
           every required gate has passed and `version` doesn't
           repeat a prior release.
"""

from __future__ import annotations

from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException, status

from app.models.production_studio import (
    BookDepartmentProgressResponse,
    ProductionPlanResponse,
    ProductionStatus,
    ProductionSummary,
    ReleaseReadinessResponse,
)
from app.services.production_studio_service import (
    ProductionStudioBookNotFoundError,
    ProductionStudioProductionNotFoundError,
    ProductionStudioReleaseError,
    create_production,
    get_book_department_progress,
    get_production_plan,
    get_production_status,
    get_release_readiness,
    release_production,
)
from app.core.canon_guard import canon_write_guard, guarded_actor

router = APIRouter(prefix="/api/production-studio", tags=["production-studio"])


class ProductionCreateRequest(BaseModel):
    name: str | None = None


@router.post("/books/{book_id}/productions", dependencies=[canon_write_guard("canon.write")], response_model=ProductionSummary)
def create_production_endpoint(book_id: str, body: ProductionCreateRequest) -> ProductionSummary:
    try:
        return create_production(book_id, body.name)
    except ProductionStudioBookNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.get("/productions/{production_id}/status", response_model=ProductionStatus)
def get_production_status_endpoint(production_id: str) -> ProductionStatus:
    try:
        return get_production_status(production_id)
    except ProductionStudioProductionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.get("/productions/{production_id}/plan", response_model=ProductionPlanResponse)
def get_production_plan_endpoint(production_id: str) -> ProductionPlanResponse:
    try:
        return get_production_plan(production_id)
    except ProductionStudioProductionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error



@router.get(
    "/books/{book_id}/department-progress",
    response_model=BookDepartmentProgressResponse,
)
def get_book_department_progress_endpoint(book_id: str) -> BookDepartmentProgressResponse:
    try:
        return get_book_department_progress(book_id)
    except ProductionStudioBookNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.get(
    "/productions/{production_id}/release-readiness",
    response_model=ReleaseReadinessResponse,
)
def get_release_readiness_endpoint(production_id: str) -> ReleaseReadinessResponse:
    try:
        return get_release_readiness(production_id)
    except ProductionStudioProductionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


class ProductionReleaseRequest(BaseModel):
    version: str
    #: Ignored (A7): the release is recorded as the signed-in session.
    released_by: str | None = None


@router.post(
    "/productions/{production_id}/release",
    dependencies=[canon_write_guard("media.publish")],
    response_model=ReleaseReadinessResponse,
)
def release_production_endpoint(
    production_id: str, body: ProductionReleaseRequest, actor: str = Depends(guarded_actor)
) -> ReleaseReadinessResponse:
    try:
        return release_production(production_id, body.version, actor)
    except ProductionStudioProductionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except ProductionStudioReleaseError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
