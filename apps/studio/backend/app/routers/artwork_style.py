"""Router for `/api/artwork-style` (v1.1.0 -- "Artwork Style Bible
Foundation"). Browse, author, and preview `StyleBible` Canon records.
No image-generation endpoint lives here -- that stays on
`/api/artwork-authoring`, unchanged.
"""

from fastapi import APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.artwork_style import (
    CreateStyleBibleRequest,
    StyleBibleDetail,
    StyleBibleSummary,
    UpdateStyleBibleRequest,
)
from app.services.artwork_style_service import (
    StyleBibleNotFoundError,
    artwork_style_service,
)
from app.core.canon_guard import canon_write_guard

router = APIRouter(prefix="/api/artwork-style", tags=["artwork-style"])


@router.get("/style-bibles", response_model=list[StyleBibleSummary])
def list_style_bibles() -> list[StyleBibleSummary]:
    return artwork_style_service.list_style_bibles()


@router.get("/style-bibles/{style_bible_id}", response_model=StyleBibleDetail)
def get_style_bible(style_bible_id: str) -> StyleBibleDetail:
    try:
        return artwork_style_service.get_style_bible(style_bible_id)
    except StyleBibleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/style-bibles",
    dependencies=[canon_write_guard("canon.write")],
    response_model=StyleBibleDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_style_bible(request: CreateStyleBibleRequest) -> StyleBibleDetail:
    try:
        return artwork_style_service.create_style_bible(request)
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Style Bible creation failed: {exc}",
        ) from exc


@router.patch("/style-bibles/{style_bible_id}", dependencies=[canon_write_guard("canon.write")], response_model=StyleBibleDetail)
def update_style_bible(
    style_bible_id: str, request: UpdateStyleBibleRequest
) -> StyleBibleDetail:
    try:
        return artwork_style_service.update_style_bible(style_bible_id, request)
    except StyleBibleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/style-bibles/{style_bible_id}/publish", dependencies=[canon_write_guard("canon.write")], response_model=StyleBibleDetail
)
def publish_style_bible(style_bible_id: str) -> StyleBibleDetail:
    try:
        return artwork_style_service.publish_style_bible(style_bible_id)
    except StyleBibleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
