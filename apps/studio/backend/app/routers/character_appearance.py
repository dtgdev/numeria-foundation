"""Router for `/api/character-appearance` (v1.2.0 -- "Character
Appearance Bible"). Browse, author, and preview `CharacterAppearance`
Canon records. Mirrors `app.routers.artwork_style`'s own shape
field-for-field. No image-generation endpoint lives here -- that
stays on `/api/artwork-authoring`, unchanged.
"""

from fastapi import APIRouter, HTTPException, status

from app.models.character_appearance import (
    CharacterAppearanceDetail,
    CharacterAppearanceSummary,
    CharacterAppearanceVocabulary,
    CharacterOption,
    CreateCharacterAppearanceRequest,
    UpdateCharacterAppearanceRequest,
)
from app.services.character_appearance_service import (
    CharacterAppearanceNotFoundError,
    CharacterNotFoundError,
    character_appearance_service,
)

router = APIRouter(prefix="/api/character-appearance", tags=["character-appearance"])


@router.get("/characters", response_model=list[CharacterOption])
def list_characters() -> list[CharacterOption]:
    return character_appearance_service.list_characters()


@router.get("/appearances", response_model=list[CharacterAppearanceSummary])
def list_character_appearances() -> list[CharacterAppearanceSummary]:
    return character_appearance_service.list_character_appearances()


@router.get("/vocabulary", response_model=CharacterAppearanceVocabulary)
def get_vocabulary() -> CharacterAppearanceVocabulary:
    return character_appearance_service.get_vocabulary()


@router.get("/appearances/{appearance_id}", response_model=CharacterAppearanceDetail)
def get_character_appearance(appearance_id: str) -> CharacterAppearanceDetail:
    try:
        return character_appearance_service.get_character_appearance(appearance_id)
    except CharacterAppearanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/appearances",
    response_model=CharacterAppearanceDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_character_appearance(
    request: CreateCharacterAppearanceRequest,
) -> CharacterAppearanceDetail:
    try:
        return character_appearance_service.create_character_appearance(request)
    except CharacterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Character Appearance creation failed: {exc}",
        ) from exc


@router.patch("/appearances/{appearance_id}", response_model=CharacterAppearanceDetail)
def update_character_appearance(
    appearance_id: str, request: UpdateCharacterAppearanceRequest
) -> CharacterAppearanceDetail:
    try:
        return character_appearance_service.update_character_appearance(
            appearance_id, request
        )
    except CharacterAppearanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/appearances/{appearance_id}/publish", response_model=CharacterAppearanceDetail
)
def publish_character_appearance(appearance_id: str) -> CharacterAppearanceDetail:
    try:
        return character_appearance_service.publish_character_appearance(appearance_id)
    except CharacterAppearanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
