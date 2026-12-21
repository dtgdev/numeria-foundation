"""Router for `/api/quality-profile` (v1.4.0 -- "Artwork Quality Gate
Foundation"). Browse, author, and preview `ArtworkQualityProfile`
Canon records, plus a read-only supported-formats endpoint. Mirrors
`app.routers.composition_bible`'s own shape field-for-field. Per-take
re-evaluation lives on `/api/artwork-authoring/artwork-takes/
{take_id}/evaluate-quality`, unchanged -- this router is Quality
Profile CRUD/preview only.
"""

from fastapi import APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.quality_profile import (
    CreateQualityProfileRequest,
    QualityFormatsResponse,
    QualityProfileDetail,
    QualityProfileSummary,
    UpdateQualityProfileRequest,
)
from app.services.quality_profile_service import (
    QualityProfileNotFoundError,
    quality_profile_service,
)
from app.core.canon_guard import canon_write_guard

router = APIRouter(prefix="/api/quality-profile", tags=["quality-profile"])


@router.get("/formats", response_model=QualityFormatsResponse)
def get_formats() -> QualityFormatsResponse:
    return quality_profile_service.get_formats()


@router.get("/quality-profiles", response_model=list[QualityProfileSummary])
def list_quality_profiles() -> list[QualityProfileSummary]:
    return quality_profile_service.list_quality_profiles()


@router.get(
    "/quality-profiles/{quality_profile_id}", response_model=QualityProfileDetail
)
def get_quality_profile(quality_profile_id: str) -> QualityProfileDetail:
    try:
        return quality_profile_service.get_quality_profile(quality_profile_id)
    except QualityProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/quality-profiles",
    dependencies=[canon_write_guard("canon.write")],
    response_model=QualityProfileDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_quality_profile(
    request: CreateQualityProfileRequest,
) -> QualityProfileDetail:
    try:
        return quality_profile_service.create_quality_profile(request)
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Quality Profile creation failed: {exc}",
        ) from exc


@router.patch(
    "/quality-profiles/{quality_profile_id}", dependencies=[canon_write_guard("canon.write")], response_model=QualityProfileDetail
)
def update_quality_profile(
    quality_profile_id: str, request: UpdateQualityProfileRequest
) -> QualityProfileDetail:
    try:
        return quality_profile_service.update_quality_profile(
            quality_profile_id, request
        )
    except QualityProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/quality-profiles/{quality_profile_id}/publish",
    dependencies=[canon_write_guard("canon.write")],
    response_model=QualityProfileDetail,
)
def publish_quality_profile(quality_profile_id: str) -> QualityProfileDetail:
    try:
        return quality_profile_service.publish_quality_profile(quality_profile_id)
    except QualityProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
