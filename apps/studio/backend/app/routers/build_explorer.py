"""`/api/build/*` -- Phase 4 ("Visual Build Explorer", v0.32.0): inspect
generated books, preview lessons, compare build outputs across
versions, explore the full generated knowledge graph, and diff Canon
revisions. ("Browse diagnostics" reuses the existing
`/api/compiler/diagnostics` from v0.29.0 -- see
`docs/architecture/VISUAL_BUILD_EXPLORER.md` for why that one bullet
needed no new backend surface.)
"""

from fastapi import APIRouter, HTTPException, Query, status

from app.models.build_explorer import (
    BuildBookDetail,
    BuildBookSummary,
    BuildHistoryComparison,
    BuildHistoryEntry,
    BuildLessonDetail,
    BuildLessonSummary,
    BuildSceneCardDetail,
    BuildSceneCardSummary,
    CanonDiffResponse,
    CanonRevision,
    FullGraphResponse,
)
from app.services.build_explorer_service import build_explorer_service
from app.services.canon_history_service import (
    InvalidRefError,
    canon_history_service,
)
from app.services.compiler_service import compiler_service


router = APIRouter(prefix="/api/build", tags=["build-explorer"])


# -- Books ----------------------------------------------------------------


@router.get("/books", response_model=list[BuildBookSummary])
def list_books() -> list[BuildBookSummary]:
    return build_explorer_service.list_books()


@router.get("/books/{book_id}", response_model=BuildBookDetail)
def get_book(book_id: str) -> BuildBookDetail:
    book = build_explorer_service.get_book(book_id)

    if book is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book '{book_id}' not found",
        )

    return book


# -- Scenes -------------------------------------------------------------


@router.get("/scenes", response_model=list[BuildSceneCardSummary])
def list_scenes() -> list[BuildSceneCardSummary]:
    return build_explorer_service.list_scenes()


@router.get("/scenes/{scene_id}", response_model=BuildSceneCardDetail)
def get_scene(scene_id: str) -> BuildSceneCardDetail:
    scene = build_explorer_service.get_scene(scene_id)

    if scene is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scene '{scene_id}' not found",
        )

    return scene


# -- Lessons ----------------------------------------------------------------


@router.get("/lessons", response_model=list[BuildLessonSummary])
def list_lessons() -> list[BuildLessonSummary]:
    return build_explorer_service.list_lessons()


@router.get("/lessons/{lesson_id}", response_model=BuildLessonDetail)
def get_lesson(lesson_id: str) -> BuildLessonDetail:
    lesson = build_explorer_service.get_lesson(lesson_id)

    if lesson is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lesson '{lesson_id}' not found",
        )

    return lesson


# -- Full knowledge graph ---------------------------------------------------


@router.get("/graph", response_model=FullGraphResponse)
def get_full_graph() -> FullGraphResponse:
    return compiler_service.get_full_graph()


# -- Build history ------------------------------------------------------


@router.get("/history", response_model=list[BuildHistoryEntry])
def get_history(
    limit: int = Query(default=50, ge=1, le=200),
) -> list[BuildHistoryEntry]:
    return compiler_service.list_history(limit=limit)


@router.get("/history/compare", response_model=BuildHistoryComparison)
def compare_history(from_id: str, to_id: str) -> BuildHistoryComparison:
    comparison = compiler_service.compare_history(from_id, to_id)

    if comparison is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both history entries were not found",
        )

    return comparison


# -- Canon revisions / diff ---------------------------------------------


@router.get("/canon-revisions", response_model=list[CanonRevision])
def list_canon_revisions(
    limit: int = Query(default=30, ge=1, le=200),
) -> list[CanonRevision]:
    return canon_history_service.list_revisions(limit=limit)


@router.get("/canon-diff", response_model=CanonDiffResponse)
def get_canon_diff(from_ref: str, to_ref: str = "HEAD") -> CanonDiffResponse:
    try:
        return canon_history_service.diff(from_ref, to_ref)
    except InvalidRefError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
