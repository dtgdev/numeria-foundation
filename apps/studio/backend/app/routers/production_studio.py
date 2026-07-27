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
"""

from __future__ import annotations

from pydantic import BaseModel

from fastapi import APIRouter, HTTPException, status

from app.models.production_studio import ProductionPlanResponse, ProductionStatus, ProductionSummary
from app.services.production_studio_service import (
    ProductionStudioBookNotFoundError,
    ProductionStudioProductionNotFoundError,
    create_production,
    get_production_plan,
    get_production_status,
)

router = APIRouter(prefix="/api/production-studio", tags=["production-studio"])


class ProductionCreateRequest(BaseModel):
    name: str | None = None


@router.post("/books/{book_id}/productions", response_model=ProductionSummary)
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
