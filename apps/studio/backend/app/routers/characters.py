"""Router for `/api/characters` (v1.7.0 -- "Canon-Governed
Character-Scene Selection"). One endpoint today, matching the
requirement spec's own Query Contract verbatim:
`GET /api/characters/{character_id}/scenes`."""

from fastapi import APIRouter, HTTPException, status

from app.models.characters import CharacterScenesResponse
from app.services.characters_service import (
    CharacterNotFoundError,
    characters_service,
)

router = APIRouter(prefix="/api/characters", tags=["characters"])


@router.get("/{character_id}/scenes", response_model=CharacterScenesResponse)
def get_scenes_for_character(character_id: str) -> CharacterScenesResponse:
    try:
        return characters_service.get_scenes_for_character(character_id)
    except CharacterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
