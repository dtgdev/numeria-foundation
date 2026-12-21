"""`/api/character-dna` -- Character DNA Studio UI backend (v2.7.1).
Mirrors `app.routers.character_appearance`'s own endpoint shape and
error-translation convention (`LookupError` -> 404, `ValueError` ->
400/409) field-for-field.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.models.character_dna import (
    ApprovalDiagnosticModel,
    ApproveCharacterDnaRequest,
    CharacterDnaDetail,
    CharacterDnaRevisionSummary,
    CharacterDnaVocabulary,
    CharacterOption,
    CreateCharacterDnaRequest,
    CreateDnaRevisionRequest,
    UpdateCharacterDnaRequest,
)
from app.services.character_dna_service import (
    CharacterDnaAlreadyExistsError,
    CharacterDnaLockedFieldError,
    CharacterDnaNotFoundError,
    CharacterNotFoundError,
    character_dna_service,
)
from numeria_forge.character_dna import DnaWorkflowError
from app.core.canon_guard import canon_write_guard, guarded_actor

router = APIRouter(prefix="/api/character-dna", tags=["character-dna"])


@router.get("/characters", response_model=list[CharacterOption])
def list_characters() -> list[CharacterOption]:
    return character_dna_service.list_characters()


@router.get("/vocabulary", response_model=CharacterDnaVocabulary)
def get_vocabulary() -> CharacterDnaVocabulary:
    return character_dna_service.get_vocabulary()


@router.get("/for-character/{character_id}", response_model=CharacterDnaDetail | None)
def get_dna_for_character(character_id: str) -> CharacterDnaDetail | None:
    return character_dna_service.get_dna_for_character(character_id)


@router.post("", dependencies=[canon_write_guard("canon.write")], response_model=CharacterDnaDetail)
def create_character_dna(request: CreateCharacterDnaRequest) -> CharacterDnaDetail:
    try:
        return character_dna_service.create_character_dna(request)
    except CharacterNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CharacterDnaAlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/{dna_id}", response_model=CharacterDnaDetail)
def get_character_dna(dna_id: str) -> CharacterDnaDetail:
    try:
        return character_dna_service.get_character_dna(dna_id)
    except CharacterDnaNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{dna_id}", dependencies=[canon_write_guard("canon.write")], response_model=CharacterDnaDetail)
def update_character_dna(dna_id: str, request: UpdateCharacterDnaRequest) -> CharacterDnaDetail:
    try:
        return character_dna_service.update_character_dna(dna_id, request)
    except CharacterDnaNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CharacterDnaLockedFieldError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/{dna_id}/validate-approval", response_model=list[ApprovalDiagnosticModel])
def validate_dna_approval(dna_id: str) -> list[ApprovalDiagnosticModel]:
    return character_dna_service.validate_dna_approval(dna_id)


@router.post("/{dna_id}/approve", dependencies=[canon_write_guard("canon.write")], response_model=CharacterDnaDetail)
def approve_character_dna(
    dna_id: str, request: ApproveCharacterDnaRequest, actor: str = Depends(guarded_actor)
) -> CharacterDnaDetail:
    try:
        return character_dna_service.approve_character_dna(
            dna_id,
            approved_by=actor,  # A7: never the request body
            change_summary=request.change_summary,
            make_default=request.make_default,
        )
    except DnaWorkflowError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{dna_id}/create-revision", dependencies=[canon_write_guard("canon.write")], response_model=CharacterDnaDetail)
def create_dna_revision(
    dna_id: str, request: CreateDnaRevisionRequest, actor: str = Depends(guarded_actor)
) -> CharacterDnaDetail:
    try:
        return character_dna_service.create_dna_revision(
            dna_id, reason=request.reason, approved_by=actor  # A7
        )
    except DnaWorkflowError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{dna_id}/history", response_model=list[CharacterDnaRevisionSummary])
def get_dna_history(dna_id: str) -> list[CharacterDnaRevisionSummary]:
    return character_dna_service.get_dna_history(dna_id)
