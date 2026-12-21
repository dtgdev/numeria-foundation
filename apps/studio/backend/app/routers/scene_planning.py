"""Router for `/api/scene-planning` (v1.6.0 -- "Scene Planning
Foundation"). Browse, author, and preview `ScenePlan` Canon records,
plus read a Book's resolved Story Timeline. Mirrors
`app.routers.character_reference_set`'s own shape field-for-field,
plus the picker endpoints (`/books`, `/scenes`, `/characters`,
`/locations`, `/learning-objectives`, `/concepts`) the Scene Planning
Studio's Details form needs, and one endpoint no prior Bible/reference
Studio needed: `/timeline/{book_id}`, the resolved, sequence-ordered
view every ScenePlan for one Book participates in.
"""

from fastapi import APIRouter, HTTPException, status

from app.core.canon_writes import CANON_INTEGRITY_ERRORS
from app.models.scene_planning import (
    BookOption,
    CharacterOption,
    ConceptOption,
    CreateScenePlanRequest,
    LearningObjectiveOption,
    LocationOption,
    SceneOption,
    ScenePlanDetail,
    ScenePlanSummary,
    StoryTimelineResponse,
    UpdateScenePlanRequest,
)
from app.services.scene_planning_service import (
    BookNotFoundError,
    ScenePlanNotFoundError,
    scene_planning_service,
)
from app.core.canon_guard import canon_write_guard

router = APIRouter(prefix="/api/scene-planning", tags=["scene-planning"])


@router.get("/books", response_model=list[BookOption])
def list_books() -> list[BookOption]:
    return scene_planning_service.list_books()


@router.get("/scenes", response_model=list[SceneOption])
def list_scenes() -> list[SceneOption]:
    return scene_planning_service.list_scenes()


@router.get("/characters", response_model=list[CharacterOption])
def list_characters() -> list[CharacterOption]:
    return scene_planning_service.list_characters()


@router.get("/locations", response_model=list[LocationOption])
def list_locations() -> list[LocationOption]:
    return scene_planning_service.list_locations()


@router.get("/learning-objectives", response_model=list[LearningObjectiveOption])
def list_learning_objectives() -> list[LearningObjectiveOption]:
    return scene_planning_service.list_learning_objectives()


@router.get("/concepts", response_model=list[ConceptOption])
def list_concepts() -> list[ConceptOption]:
    return scene_planning_service.list_concepts()


@router.get("/scene-plans", response_model=list[ScenePlanSummary])
def list_scene_plans(
    book_id: str | None = None, character_id: str | None = None
) -> list[ScenePlanSummary]:
    return scene_planning_service.list_scene_plans(book_id, character_id)


@router.get("/scene-plans/{scene_plan_id}", response_model=ScenePlanDetail)
def get_scene_plan(scene_plan_id: str) -> ScenePlanDetail:
    try:
        return scene_planning_service.get_scene_plan(scene_plan_id)
    except ScenePlanNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/scene-plans", dependencies=[canon_write_guard("canon.write")], response_model=ScenePlanDetail, status_code=status.HTTP_201_CREATED
)
def create_scene_plan(request: CreateScenePlanRequest) -> ScenePlanDetail:
    try:
        return scene_planning_service.create_scene_plan(request)
    except BookNotFoundError as exc:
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
            detail=f"Scene Plan creation failed: {exc}",
        ) from exc


@router.patch("/scene-plans/{scene_plan_id}", dependencies=[canon_write_guard("canon.write")], response_model=ScenePlanDetail)
def update_scene_plan(
    scene_plan_id: str, request: UpdateScenePlanRequest
) -> ScenePlanDetail:
    try:
        return scene_planning_service.update_scene_plan(scene_plan_id, request)
    except ScenePlanNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post("/scene-plans/{scene_plan_id}/publish", dependencies=[canon_write_guard("canon.write")], response_model=ScenePlanDetail)
def publish_scene_plan(scene_plan_id: str) -> ScenePlanDetail:
    try:
        return scene_planning_service.publish_scene_plan(scene_plan_id)
    except ScenePlanNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.get("/timeline/{book_id}", response_model=StoryTimelineResponse)
def get_story_timeline(book_id: str) -> StoryTimelineResponse:
    try:
        return scene_planning_service.get_story_timeline(book_id)
    except BookNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
