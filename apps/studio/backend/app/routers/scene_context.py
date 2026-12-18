"""v4.35.0 -- Scene Context & Assisted Story Direction endpoints."""

from __future__ import annotations

from fastapi import Depends, APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.scene_context import (
    SceneAssistRequest,
    SceneAssistResponse,
    SceneContextApplyRequest,
    SceneContextApplyResponse,
)
from app.services.ai_assist_service import AiAssistUnavailableError
from app.services.scene_context_service import scene_context_service

from app.core.workspace_access import require_direct_canon_write

router = APIRouter(prefix="/api/scenes", tags=["scene-context"])


@router.post(
    "/{scene_id}/assist", response_model=SceneAssistResponse
)
def assist_scene_field(
    scene_id: str, request: SceneAssistRequest
) -> SceneAssistResponse:
    try:
        return scene_context_service.assist(scene_id, request.field)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AiAssistUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scene assistance failed: {exc}",
        ) from exc


@router.post(
    "/{scene_id}/apply-context",
    response_model=SceneContextApplyResponse,
    dependencies=[Depends(require_direct_canon_write)],  # D11 (a)
)
def apply_scene_context(
    scene_id: str, request: SceneContextApplyRequest
) -> SceneContextApplyResponse:
    try:
        return scene_context_service.apply(
            scene_id, request.field, request.value
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scene context write failed: {exc}",
        ) from exc
