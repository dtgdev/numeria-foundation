"""Router for `/api/composition-bible` (v1.3.0 -- "Composition Bible
Foundation"). Browse, author, and preview `CompositionBible` Canon
records, plus a read-only vocabulary endpoint. Mirrors
`app.routers.artwork_style`/`app.routers.character_appearance`'s own
shape field-for-field. No image-generation endpoint lives here --
that stays on `/api/artwork-authoring`, unchanged.
"""

from fastapi import APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.composition_bible import (
    CompositionBibleDetail,
    CompositionBibleSummary,
    CompositionVocabulary,
    CreateCompositionBibleRequest,
    UpdateCompositionBibleRequest,
)
from app.services.composition_bible_service import (
    CompositionBibleNotFoundError,
    composition_bible_service,
)
from app.core.canon_guard import canon_write_guard

router = APIRouter(prefix="/api/composition-bible", tags=["composition-bible"])


@router.get("/vocabulary", response_model=CompositionVocabulary)
def get_vocabulary() -> CompositionVocabulary:
    return composition_bible_service.get_vocabulary()


@router.get("/composition-bibles", response_model=list[CompositionBibleSummary])
def list_composition_bibles() -> list[CompositionBibleSummary]:
    return composition_bible_service.list_composition_bibles()


@router.get(
    "/composition-bibles/{composition_bible_id}", response_model=CompositionBibleDetail
)
def get_composition_bible(composition_bible_id: str) -> CompositionBibleDetail:
    try:
        return composition_bible_service.get_composition_bible(composition_bible_id)
    except CompositionBibleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/composition-bibles",
    dependencies=[canon_write_guard("canon.write")],
    response_model=CompositionBibleDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_composition_bible(
    request: CreateCompositionBibleRequest,
) -> CompositionBibleDetail:
    try:
        return composition_bible_service.create_composition_bible(request)
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Composition Bible creation failed: {exc}",
        ) from exc


@router.patch(
    "/composition-bibles/{composition_bible_id}", dependencies=[canon_write_guard("canon.write")], response_model=CompositionBibleDetail
)
def update_composition_bible(
    composition_bible_id: str, request: UpdateCompositionBibleRequest
) -> CompositionBibleDetail:
    try:
        return composition_bible_service.update_composition_bible(
            composition_bible_id, request
        )
    except CompositionBibleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/composition-bibles/{composition_bible_id}/publish",
    dependencies=[canon_write_guard("canon.write")],
    response_model=CompositionBibleDetail,
)
def publish_composition_bible(composition_bible_id: str) -> CompositionBibleDetail:
    try:
        return composition_bible_service.publish_composition_bible(composition_bible_id)
    except CompositionBibleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
