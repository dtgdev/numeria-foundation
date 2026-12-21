"""Router for `/api/character-reference-set` (v1.5.0 -- "Character
Reference Set Foundation"). Browse, author, and preview
`CharacterReferenceSet` Canon records. Mirrors
`app.routers.character_appearance`'s own shape field-for-field, plus
two reference-picker endpoints (`/roles`, `/published-takes`) a
governed-list-of-pointers record needs that a flat-fields Bible
doesn't.
"""

from fastapi import APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.character_reference_set import (
    CharacterOption,
    CharacterReferenceSetDetail,
    CharacterReferenceSetSummary,
    CreateCharacterReferenceSetRequest,
    PublishedTakeOption,
    UpdateCharacterReferenceSetRequest,
)
from app.services.character_reference_set_service import (
    CharacterNotFoundError,
    CharacterReferenceSetNotFoundError,
    character_reference_set_service,
)
from app.core.canon_guard import canon_write_guard

router = APIRouter(prefix="/api/character-reference-set", tags=["character-reference-set"])


@router.get("/characters", response_model=list[CharacterOption])
def list_characters() -> list[CharacterOption]:
    return character_reference_set_service.list_characters()


@router.get("/roles", response_model=list[str])
def list_roles() -> list[str]:
    return character_reference_set_service.list_roles()


@router.get("/published-takes", response_model=list[PublishedTakeOption])
def list_published_takes(character_id: str | None = None) -> list[PublishedTakeOption]:
    return character_reference_set_service.list_published_takes(character_id)


@router.get("/reference-sets", response_model=list[CharacterReferenceSetSummary])
def list_character_reference_sets() -> list[CharacterReferenceSetSummary]:
    return character_reference_set_service.list_character_reference_sets()


@router.get("/reference-sets/{reference_set_id}", response_model=CharacterReferenceSetDetail)
def get_character_reference_set(reference_set_id: str) -> CharacterReferenceSetDetail:
    try:
        return character_reference_set_service.get_character_reference_set(reference_set_id)
    except CharacterReferenceSetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/reference-sets",
    dependencies=[canon_write_guard("canon.write")],
    response_model=CharacterReferenceSetDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_character_reference_set(
    request: CreateCharacterReferenceSetRequest,
) -> CharacterReferenceSetDetail:
    try:
        return character_reference_set_service.create_character_reference_set(request)
    except CharacterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Character Reference Set creation failed: {exc}",
        ) from exc


@router.patch(
    "/reference-sets/{reference_set_id}", dependencies=[canon_write_guard("canon.write")], response_model=CharacterReferenceSetDetail
)
def update_character_reference_set(
    reference_set_id: str, request: UpdateCharacterReferenceSetRequest
) -> CharacterReferenceSetDetail:
    try:
        return character_reference_set_service.update_character_reference_set(
            reference_set_id, request
        )
    except CharacterReferenceSetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/reference-sets/{reference_set_id}/publish",
    dependencies=[canon_write_guard("canon.write")],
    response_model=CharacterReferenceSetDetail,
)
def publish_character_reference_set(reference_set_id: str) -> CharacterReferenceSetDetail:
    try:
        return character_reference_set_service.publish_character_reference_set(
            reference_set_id
        )
    except CharacterReferenceSetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
