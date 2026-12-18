from fastapi import APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.ai import AiDraftRequest, AiDraftResponse, AiStatusResponse
from app.services.ai_assist_service import (
    AiAssistUnavailableError,
    ai_assist_service,
)


router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/status", response_model=AiStatusResponse)
def get_ai_status() -> AiStatusResponse:
    return ai_assist_service.get_status()


@router.post("/draft", response_model=AiDraftResponse)
def generate_ai_draft(request: AiDraftRequest) -> AiDraftResponse:
    try:
        return ai_assist_service.generate_draft(
            entity_type=request.entity_type,
            brief=request.brief,
            partial=request.partial,
        )
    except AiAssistUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI draft generation failed: {exc}",
        ) from exc
