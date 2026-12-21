from fastapi import APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.voice_authoring import (
    CreateVoiceLineRequest,
    GenerateAudioResponse,
    PublishedVoiceLine,
    RejectTakeRequest,
    TakeActionResponse,
    UpdateVoiceLineRequest,
    VoiceBlock,
    VoiceBlockUpdate,
    VoiceLineDetail,
)
from app.services.voice_authoring_service import (
    CharacterNotFoundError,
    VoiceLineNotFoundError,
    voice_authoring_service,
)
from app.core.canon_guard import canon_write_guard


router = APIRouter(prefix="/api/voice-authoring", tags=["voice-authoring"])


@router.get(
    "/characters/{character_id}/voice",
    response_model=VoiceBlock,
)
def get_voice_block(character_id: str) -> VoiceBlock:
    try:
        return VoiceBlock(**voice_authoring_service.get_voice_block(character_id))
    except CharacterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.put(
    "/characters/{character_id}/voice",
    dependencies=[canon_write_guard("canon.write")],
    response_model=VoiceBlock,
)
def update_voice_block(character_id: str, update: VoiceBlockUpdate) -> VoiceBlock:
    try:
        return VoiceBlock(
            **voice_authoring_service.update_voice_block(character_id, update)
        )
    except CharacterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/voice-lines",
    dependencies=[canon_write_guard("canon.write")],
    response_model=PublishedVoiceLine,
    status_code=status.HTTP_201_CREATED,
)
def create_voice_line(request: CreateVoiceLineRequest) -> PublishedVoiceLine:
    try:
        return voice_authoring_service.create_voice_line(request)
    except CharacterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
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
            detail=f"VoiceLine publication failed: {exc}",
        ) from exc


@router.get(
    "/voice-lines/{voice_line_id}",
    response_model=VoiceLineDetail,
)
def get_voice_line(voice_line_id: str) -> VoiceLineDetail:
    try:
        return voice_authoring_service.get_voice_line_detail(voice_line_id)
    except VoiceLineNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.patch(
    "/voice-lines/{voice_line_id}",
    dependencies=[canon_write_guard("canon.write")],
    response_model=VoiceLineDetail,
)
def update_voice_line(
    voice_line_id: str, update: UpdateVoiceLineRequest
) -> VoiceLineDetail:
    try:
        voice_authoring_service.update_voice_line(voice_line_id, update)
        return voice_authoring_service.get_voice_line_detail(voice_line_id)
    except VoiceLineNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/voice-lines/{voice_line_id}/generate",
    dependencies=[canon_write_guard("media.generate")],
    response_model=GenerateAudioResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_audio(voice_line_id: str) -> GenerateAudioResponse:
    try:
        return voice_authoring_service.generate_audio(voice_line_id)
    except VoiceLineNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/takes/{take_id}/approve",
    dependencies=[canon_write_guard("media.approve")],
    response_model=TakeActionResponse,
)
def approve_take(take_id: str) -> TakeActionResponse:
    try:
        return voice_authoring_service.approve_take(take_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/takes/{take_id}/reject",
    dependencies=[canon_write_guard("media.approve")],
    response_model=TakeActionResponse,
)
def reject_take(take_id: str, request: RejectTakeRequest) -> TakeActionResponse:
    try:
        return voice_authoring_service.reject_take(take_id, request.reason)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/takes/{take_id}/publish",
    dependencies=[canon_write_guard("media.publish")],
    response_model=TakeActionResponse,
)
def publish_take(take_id: str) -> TakeActionResponse:
    try:
        return voice_authoring_service.publish_take(take_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
