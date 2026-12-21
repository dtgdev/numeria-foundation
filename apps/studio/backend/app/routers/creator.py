from fastapi import (
    Depends,
    APIRouter,
    HTTPException,
    status,
)

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.creator import (
    CharacterDraft,
    CharacterValidationResult,
    ConceptDraft,
    ConceptValidationResult,
    PublishedCharacter,
    PublishedConcept,
    PublishedRelationship,
    PublishedScene,
    RelationshipDraft,
    RelationshipValidationResult,
    SceneDraft,
    SceneValidationResult,
)
from app.services.concept_creator_service import concept_creator_service
from app.services.creator_service import (
    character_creator_service,
    relationship_creator_service,
)
from app.services.scene_creator_service import scene_creator_service


from app.core.canon_guard import canon_write_guard

router = APIRouter(
    prefix="/api/creator",
    tags=["creator"],
)


@router.post(
    "/characters/validate",
    response_model=CharacterValidationResult,
)
def validate_character(
    draft: CharacterDraft,
) -> CharacterValidationResult:
    return character_creator_service.validate(
        draft
    )


@router.post(
    "/characters/publish",
    response_model=PublishedCharacter,
    status_code=status.HTTP_201_CREATED,
    dependencies=[canon_write_guard("canon.write")],  # A1 (formerly D11 (a))
)
def publish_character(
    draft: CharacterDraft,
) -> PublishedCharacter:
    try:
        return character_creator_service.publish(
            draft
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=(
                status.HTTP_500_INTERNAL_SERVER_ERROR
            ),
            detail=(
                "Character publication failed: "
                f"{exc}"
            ),
        ) from exc


@router.post(
    "/relationships/validate",
    response_model=RelationshipValidationResult,
)
def validate_relationship(
    draft: RelationshipDraft,
) -> RelationshipValidationResult:
    return relationship_creator_service.validate(
        draft
    )


@router.post(
    "/relationships/publish",
    dependencies=[canon_write_guard("canon.write")],
    response_model=PublishedRelationship,
    status_code=status.HTTP_201_CREATED,
)
def publish_relationship(
    draft: RelationshipDraft,
) -> PublishedRelationship:
    try:
        return (
            relationship_creator_service.publish(
                draft
            )
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=(
                status.HTTP_500_INTERNAL_SERVER_ERROR
            ),
            detail=(
                "Relationship publication failed: "
                f"{exc}"
            ),
        ) from exc


@router.post(
    "/concepts/validate",
    response_model=ConceptValidationResult,
)
def validate_concept(
    draft: ConceptDraft,
) -> ConceptValidationResult:
    return concept_creator_service.validate(draft)


@router.post(
    "/concepts/publish",
    dependencies=[canon_write_guard("canon.write")],
    response_model=PublishedConcept,
    status_code=status.HTTP_201_CREATED,
)
def publish_concept(
    draft: ConceptDraft,
) -> PublishedConcept:
    try:
        return concept_creator_service.publish(draft)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Concept publication failed: {exc}",
        ) from exc


@router.post(
    "/scenes/validate",
    response_model=SceneValidationResult,
)
def validate_scene(
    draft: SceneDraft,
) -> SceneValidationResult:
    return scene_creator_service.validate(draft)


@router.post(
    "/scenes/publish",
    response_model=PublishedScene,
    status_code=status.HTTP_201_CREATED,
    dependencies=[canon_write_guard("canon.write")],  # A1 (formerly D11 (a))
)
def publish_scene(
    draft: SceneDraft,
) -> PublishedScene:
    try:
        return scene_creator_service.publish(draft)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except CANON_INTEGRITY_ERRORS:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scene publication failed: {exc}",
        ) from exc
