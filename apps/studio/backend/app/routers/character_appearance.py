"""Router for `/api/character-appearance` (v1.2.0 -- "Character
Appearance Bible"). Browse, author, and preview `CharacterAppearance`
Canon records. Mirrors `app.routers.artwork_style`'s own shape
field-for-field. No image-generation endpoint lives here -- that
stays on `/api/artwork-authoring`, unchanged.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from numeria_forge.appearance import AppearanceWorkflowError

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.character_appearance import (
    ApprovalDiagnosticModel,
    ApproveCharacterAppearanceRequest,
    CharacterAppearanceDetail,
    CharacterAppearanceRevisionSummary,
    CharacterAppearanceSummary,
    CharacterAppearanceVocabulary,
    CharacterOption,
    CreateCharacterAppearanceRequest,
    UpdateCharacterAppearanceRequest,
)
from app.services.character_appearance_service import (
    CharacterAppearanceCanonImmutableError,
    CharacterAppearanceNotFoundError,
    CharacterNotFoundError,
    character_appearance_service,
)
from app.core.canon_guard import canon_write_guard, guarded_actor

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
    dependencies=[canon_write_guard("canon.write")],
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
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Character Appearance creation failed: {exc}",
        ) from exc


@router.patch("/appearances/{appearance_id}", dependencies=[canon_write_guard("canon.write")], response_model=CharacterAppearanceDetail)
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
    except CharacterAppearanceCanonImmutableError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


# ------------------------------------------------- v1.8.0 Workflow
# "Character Appearance Approval & Publishing Workflow". Four new
# endpoints replacing the old, unvalidated `/publish` shortcut:
# `/validate-approval` (read-only diagnostics), `/approve` (the only
# DRAFT -> CANON transition), `/create-revision` (the only way to
# edit an already-CANON record), `/history` (AC-8's version history).


@router.get(
    "/appearances/{appearance_id}/validate-approval",
    response_model=list[ApprovalDiagnosticModel],
)
def validate_appearance_approval(appearance_id: str) -> list[ApprovalDiagnosticModel]:
    return character_appearance_service.validate_appearance_approval(appearance_id)


@router.post(
    "/appearances/{appearance_id}/approve", dependencies=[canon_write_guard("canon.write")], response_model=CharacterAppearanceDetail
)
def approve_character_appearance(
    appearance_id: str,
    request: ApproveCharacterAppearanceRequest,
    actor: str = Depends(guarded_actor),
) -> CharacterAppearanceDetail:
    try:
        return character_appearance_service.approve_character_appearance(
            appearance_id,
            approved_by=actor,  # A7: never the request body
            change_summary=request.change_summary,
            make_default=request.make_default,
        )
    except CharacterAppearanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AppearanceWorkflowError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc


@router.post(
    "/appearances/{appearance_id}/create-revision",
    dependencies=[canon_write_guard("canon.write")],
    response_model=CharacterAppearanceDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_appearance_revision(appearance_id: str) -> CharacterAppearanceDetail:
    try:
        return character_appearance_service.create_appearance_revision(appearance_id)
    except CharacterAppearanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AppearanceWorkflowError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc


@router.get(
    "/appearances/{appearance_id}/history",
    response_model=list[CharacterAppearanceRevisionSummary],
)
def get_appearance_history(appearance_id: str) -> list[CharacterAppearanceRevisionSummary]:
    return character_appearance_service.get_appearance_history(appearance_id)
