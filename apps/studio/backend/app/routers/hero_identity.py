"""v4.39.0 -- Hero Identity Studio endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.hero_identity import (
    HeroIdentityApplyRequest,
    HeroIdentityApplyResponse,
    HeroIdentityVocabularyResponse,
)
from app.services.hero_identity_service import hero_identity_service
from app.core.canon_guard import canon_write_guard

router = APIRouter(prefix="/api/characters", tags=["hero-identity"])


@router.get(
    "/identity/vocabulary",
    response_model=HeroIdentityVocabularyResponse,
)
def identity_vocabulary() -> HeroIdentityVocabularyResponse:
    return hero_identity_service.vocabulary()


@router.post(
    "/{character_id}/identity",
    dependencies=[canon_write_guard("canon.write")],
    response_model=HeroIdentityApplyResponse,
)
def apply_hero_identity(
    character_id: str, request: HeroIdentityApplyRequest
) -> HeroIdentityApplyResponse:
    try:
        return hero_identity_service.apply(
            character_id, request.field, request.value
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Identity write failed: {exc}",
        ) from exc
