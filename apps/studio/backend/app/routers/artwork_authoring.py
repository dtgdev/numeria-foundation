from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.models.artwork_authoring import (
    ArtworkActionResponse,
    ArtworkDetail,
    AttachAssetResponse,
    CreateArtworkRequest,
    PortraitSlotRequest,
    PublishedArtwork,
    RejectArtworkRequest,
    UpdateArtworkRequest,
)
from app.services.artwork_authoring_service import (
    ArtworkNotFoundError,
    CharacterNotFoundError,
    artwork_authoring_service,
)


router = APIRouter(prefix="/api/artwork-authoring", tags=["artwork-authoring"])


@router.post(
    "/artwork",
    response_model=PublishedArtwork,
    status_code=status.HTTP_201_CREATED,
)
def create_artwork(request: CreateArtworkRequest) -> PublishedArtwork:
    try:
        return artwork_authoring_service.create_artwork(request)
    except (CharacterNotFoundError, ArtworkNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Artwork publication failed: {exc}",
        ) from exc


@router.get(
    "/artwork/{artwork_id}",
    response_model=ArtworkDetail,
)
def get_artwork(artwork_id: str) -> ArtworkDetail:
    try:
        return artwork_authoring_service.get_artwork_detail(artwork_id)
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.patch(
    "/artwork/{artwork_id}",
    response_model=ArtworkDetail,
)
def update_artwork(artwork_id: str, update: UpdateArtworkRequest) -> ArtworkDetail:
    try:
        return artwork_authoring_service.update_artwork(artwork_id, update)
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/artwork/{artwork_id}/asset",
    response_model=AttachAssetResponse,
)
async def attach_asset(
    artwork_id: str, file: UploadFile = File(...)
) -> AttachAssetResponse:
    try:
        content = await file.read()
        return artwork_authoring_service.attach_asset(
            artwork_id, file.filename or "asset", content
        )
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.post(
    "/artwork/{artwork_id}/approve",
    response_model=ArtworkActionResponse,
)
def approve_artwork(artwork_id: str) -> ArtworkActionResponse:
    try:
        return artwork_authoring_service.approve_artwork(artwork_id)
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/artwork/{artwork_id}/reject",
    response_model=ArtworkActionResponse,
)
def reject_artwork(
    artwork_id: str, request: RejectArtworkRequest
) -> ArtworkActionResponse:
    try:
        return artwork_authoring_service.reject_artwork(artwork_id, request.reason)
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/artwork/{artwork_id}/portrait-slot",
    response_model=ArtworkActionResponse,
)
def set_portrait_slot(
    artwork_id: str, request: PortraitSlotRequest
) -> ArtworkActionResponse:
    try:
        return artwork_authoring_service.set_portrait_slot(
            artwork_id, request.enabled
        )
    except ArtworkNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
