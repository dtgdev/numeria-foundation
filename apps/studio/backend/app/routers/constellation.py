"""Router for `/api/constellations` (Task 3 -- "Constellation
Framework"). Browse every governed `Constellation` Canon record,
optionally filtered to one Galaxy (`?galaxy=<slug>`), plus Approve/
Publish/Create-Revision. Mirrors `app.routers.galaxy`'s own shape and
workflow-error handling exactly.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.models.constellation import ConstellationDetailModel, ConstellationSummaryModel
from app.services.constellation_service import (
    ConstellationNotFoundError,
    ConstellationWorkflowError,
    constellation_service,
)
from app.core.canon_guard import canon_write_guard

router = APIRouter(prefix="/api/constellations", tags=["constellations"])


def _raise_workflow_error(exc: ConstellationWorkflowError) -> None:
    if exc.code is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={"code": exc.code, "message": str(exc)},
    ) from exc


@router.get("", response_model=list[ConstellationSummaryModel])
def list_constellations(galaxy: str | None = None) -> list[ConstellationSummaryModel]:
    return constellation_service.list_constellations(galaxy=galaxy)


@router.get("/{identifier}", response_model=ConstellationDetailModel)
def get_constellation(identifier: str) -> ConstellationDetailModel:
    try:
        return constellation_service.get_constellation(identifier)
    except ConstellationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post("/{constellation_id}/approve", dependencies=[canon_write_guard("canon.write")], response_model=ConstellationDetailModel)
def approve_constellation(constellation_id: str) -> ConstellationDetailModel:
    try:
        return constellation_service.approve_constellation(constellation_id)
    except ConstellationWorkflowError as exc:
        _raise_workflow_error(exc)
        raise


@router.post("/{constellation_id}/publish", dependencies=[canon_write_guard("canon.write")], response_model=ConstellationDetailModel)
def publish_constellation(constellation_id: str) -> ConstellationDetailModel:
    try:
        return constellation_service.publish_constellation(constellation_id)
    except ConstellationWorkflowError as exc:
        _raise_workflow_error(exc)
        raise


@router.post(
    "/{constellation_id}/create-revision",
    dependencies=[canon_write_guard("canon.write")],
    response_model=ConstellationDetailModel,
    status_code=status.HTTP_201_CREATED,
)
def create_constellation_revision(constellation_id: str) -> ConstellationDetailModel:
    try:
        return constellation_service.create_revision(constellation_id)
    except ConstellationWorkflowError as exc:
        _raise_workflow_error(exc)
        raise
