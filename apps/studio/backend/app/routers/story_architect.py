from fastapi import Depends, APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.story_architect import (
    StoryAlignmentRequest,
    StoryAlignmentResponse,
    StoryBlueprintDraftRequest,
    StoryBlueprintDraftResponse,
    StoryBlueprintPublishRequest,
    StoryBlueprintPublishResult,
    StoryBlueprintValidationResult,
)
from app.services.story_architect_service import (
    StoryArchitectUnavailableError,
    story_architect_service,
)


from app.core.workspace_access import require_direct_canon_write

router = APIRouter(prefix="/api/story-architect", tags=["story-architect"])


@router.post("/blueprint", response_model=StoryBlueprintDraftResponse)
def generate_story_blueprint(
    request: StoryBlueprintDraftRequest,
) -> StoryBlueprintDraftResponse:
    try:
        return story_architect_service.generate_blueprint(
            brief=request.brief,
            hero_id=request.hero_id,
        )
    except StoryArchitectUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Story Blueprint generation failed: {exc}",
        ) from exc


@router.post("/validate", response_model=StoryBlueprintValidationResult)
def validate_story_blueprint(
    request: StoryBlueprintPublishRequest,
) -> StoryBlueprintValidationResult:
    return story_architect_service.validate(request)


@router.post(
    "/publish",
    response_model=StoryBlueprintPublishResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_direct_canon_write)],  # D11 (a)
)
def publish_story_blueprint(
    request: StoryBlueprintPublishRequest,
) -> StoryBlueprintPublishResult:
    try:
        return story_architect_service.publish(request)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Story Blueprint publication failed: {exc}",
        ) from exc


@router.post("/align", response_model=StoryAlignmentResponse)
def align_story_blueprint(
    request: StoryAlignmentRequest,
) -> StoryAlignmentResponse:
    try:
        return story_architect_service.align_blueprint(request)
    except StoryArchitectUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Blueprint Alignment review failed: {exc}",
        ) from exc
