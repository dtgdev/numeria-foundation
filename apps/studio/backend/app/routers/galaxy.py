"""Router for `/api/galaxies` (Task 2 -- "Galaxy Canon System"). Browse
every governed `Galaxy` Canon record with its live exploration state,
plus Approve/Publish/Create-Revision -- the governance actions the
PRD names ("Each galaxy supports: Draft, Approved, Published,
Revision"). Mirrors `app.routers.character_appearance`'s own
workflow-error handling shape.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.models.galaxy import GalaxyDetailModel, GalaxySummaryModel
from app.services.galaxy_service import (
    GalaxyNotFoundError,
    GalaxyWorkflowError,
    galaxy_service,
)
from app.core.canon_guard import canon_write_guard

router = APIRouter(prefix="/api/galaxies", tags=["galaxies"])


def _raise_workflow_error(exc: GalaxyWorkflowError) -> None:
    #: `_find_galaxy()` inside `numeria_forge.galaxy.workflow` raises
    #: a bare, uncoded `GalaxyWorkflowError` for "no such galaxy" --
    #: everything else it raises carries a `.code`. Treat the coded
    #: cases as a blocked transition (400) and the uncoded case as
    #: not-found (404), same distinction
    #: `app.routers.character_appearance` draws between
    #: `CharacterAppearanceNotFoundError` and `AppearanceWorkflowError`.
    if exc.code is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={"code": exc.code, "message": str(exc)},
    ) from exc


@router.get("", response_model=list[GalaxySummaryModel])
def list_galaxies() -> list[GalaxySummaryModel]:
    return galaxy_service.list_galaxies()


@router.get("/{identifier}", response_model=GalaxyDetailModel)
def get_galaxy(identifier: str) -> GalaxyDetailModel:
    try:
        return galaxy_service.get_galaxy(identifier)
    except GalaxyNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post("/{galaxy_id}/approve", dependencies=[canon_write_guard("canon.write")], response_model=GalaxyDetailModel)
def approve_galaxy(galaxy_id: str) -> GalaxyDetailModel:
    try:
        return galaxy_service.approve_galaxy(galaxy_id)
    except GalaxyWorkflowError as exc:
        _raise_workflow_error(exc)
        raise  # unreachable, satisfies type checkers


@router.post("/{galaxy_id}/publish", dependencies=[canon_write_guard("canon.write")], response_model=GalaxyDetailModel)
def publish_galaxy(galaxy_id: str) -> GalaxyDetailModel:
    try:
        return galaxy_service.publish_galaxy(galaxy_id)
    except GalaxyWorkflowError as exc:
        _raise_workflow_error(exc)
        raise


@router.post(
    "/{galaxy_id}/create-revision",
    dependencies=[canon_write_guard("canon.write")],
    response_model=GalaxyDetailModel,
    status_code=status.HTTP_201_CREATED,
)
def create_galaxy_revision(galaxy_id: str) -> GalaxyDetailModel:
    try:
        return galaxy_service.create_revision(galaxy_id)
    except GalaxyWorkflowError as exc:
        _raise_workflow_error(exc)
        raise
