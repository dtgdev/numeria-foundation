"""`/api/animation-studio` (v0.84.0 -- "Animation Studio Foundation").

    POST /api/animation-studio/reels/{reel_id}/directions
        -- author a new AnimationDirection for this Reel + the formal
           HAS_ANIMATION_DIRECTION edge.

    PATCH /api/animation-studio/directions/{direction_id}
        -- patch camera_plan/transition_plan/caption/music/
           title_cards/export_defaults (each provided block replaces
           it wholesale).

    POST /api/animation-studio/reels/{reel_id}/compile
        -- resolve, time, and write this Reel's manifest.json +
           assets/ (the exact same compile_reel() forge reel compile
           uses) -- required once before preview/export can resolve.

    GET /api/animation-studio/directions/{direction_id}/preview
        -- resolve the direction against its Reel's compiled
           manifest: readiness diagnostics + resolved per-frame
           camera plan, no MP4 written. "No export required."

    POST /api/animation-studio/directions/{direction_id}/export
        -- Export -> Resolve Reel -> Resolve Direction -> Render MP4.

    GET /api/animation-studio/reels/{reel_id}/artifacts/{artifact_path:path}
        -- serve a rendered file from this reel's own
           build/reels/{reel_id}/ directory (e.g.
           animations/{direction_id}.mp4).

Deliberately no GET for a direction's own authored fields -- already
fully visible client-side through the entity graph `useStudio()`
loads once for the whole app (see `app/models/animation_studio.py`'s
docstring).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.models.animation_studio import (
    AnimationCompileResult,
    AnimationDirectionCreateRequest,
    AnimationDirectionSummary,
    AnimationDirectionUpdateRequest,
    AnimationExportResult,
    AnimationPreviewResult,
)
from app.services.animation_studio_service import (
    AnimationStudioArtifactNotFoundError,
    AnimationStudioDirectionNotFoundError,
    AnimationStudioNotCompiledError,
    AnimationStudioNotReadyError,
    AnimationStudioPathTraversalError,
    AnimationStudioReelNotFoundError,
    compile_reel_for_animation,
    create_direction,
    export_direction,
    preview_direction,
    resolve_artifact,
    update_direction,
)

router = APIRouter(prefix="/api/animation-studio", tags=["animation-studio"])


@router.post("/reels/{reel_id}/directions", response_model=AnimationDirectionSummary)
def create_direction_endpoint(reel_id: str, body: AnimationDirectionCreateRequest) -> AnimationDirectionSummary:
    try:
        return create_direction(reel_id, body)
    except AnimationStudioReelNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.patch("/directions/{direction_id}", response_model=AnimationDirectionSummary)
def update_direction_endpoint(direction_id: str, body: AnimationDirectionUpdateRequest) -> AnimationDirectionSummary:
    try:
        return update_direction(direction_id, body)
    except AnimationStudioDirectionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.post("/reels/{reel_id}/compile", response_model=AnimationCompileResult)
def compile_reel_endpoint(reel_id: str) -> AnimationCompileResult:
    try:
        return compile_reel_for_animation(reel_id)
    except AnimationStudioReelNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.get("/directions/{direction_id}/preview", response_model=AnimationPreviewResult)
def preview_direction_endpoint(direction_id: str) -> AnimationPreviewResult:
    try:
        return preview_direction(direction_id)
    except AnimationStudioDirectionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except AnimationStudioNotCompiledError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error


@router.post("/directions/{direction_id}/export", response_model=AnimationExportResult)
def export_direction_endpoint(direction_id: str) -> AnimationExportResult:
    try:
        return export_direction(direction_id)
    except AnimationStudioDirectionNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except AnimationStudioNotCompiledError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    except AnimationStudioNotReadyError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "animation.not-ready",
                "message": "readiness check failed",
                "diagnostics": [d.model_dump() for d in error.diagnostics],
            },
        ) from error


@router.get("/reels/{reel_id}/artifacts/{artifact_path:path}")
def get_artifact(reel_id: str, artifact_path: str) -> Response:
    try:
        path, media_type = resolve_artifact(reel_id, artifact_path)
    except AnimationStudioPathTraversalError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    except AnimationStudioArtifactNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error

    return Response(
        content=path.read_bytes(),
        media_type=media_type,
        headers={"Content-Length": str(path.stat().st_size)},
    )
