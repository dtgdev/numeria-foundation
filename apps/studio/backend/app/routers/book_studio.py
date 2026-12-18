"""`/api/book-studio` (v0.71.0 -- "Book Studio").

    POST /api/book-studio/books/{book_id}/compile
        -- resolve, compose, and render this Book for real (the same
           `compile_book()` entry point `forge book compile` and
           `CompileBooksStage` use), returning per-page diagnostics
           and the list of files just written.

    GET  /api/book-studio/books/{book_id}/artifacts/{artifact_path:path}
        -- serve one file from this book's own
           `build/books/{book_id}/` directory (book.html, book.pdf,
           manifest.json, pages/page-NNN.html, ...). 404 if the
           artifact doesn't exist yet -- most often because this book
           hasn't been compiled.

Deliberately no GET for page-level detail/resolution-status -- that
data is already fully available client-side through the entity graph
`useStudio()` loads once for the whole app (see
`app/models/book_studio.py`'s docstring).

v5.4.0 ("Book Creation Flow") adds the Learning Model editing surface
`ProductionWorkflowCard` has declined since v5.2.0:

    GET /api/book-studio/scenes/{scene_id}/learning
        -- a Scene's current `learning:` block (empty defaults if
           unauthored).

    PUT /api/book-studio/scenes/{scene_id}/learning
        -- full-replace write of a Scene's `learning:` block, the
           same "small block, whole-form round-trip" shape
           `/api/voice-authoring/characters/{id}/voice` established.
"""

from __future__ import annotations

from fastapi import Depends, APIRouter, HTTPException, Response, status

from app.models.book_studio import (
    BookCompileResult,
    LearningBlock,
    LearningBlockUpdate,
)
from app.services.book_studio_service import (
    BookStudioArtifactNotFoundError,
    BookStudioBookNotFoundError,
    BookStudioPathTraversalError,
    BookStudioSceneNotFoundError,
    compile_book,
    get_learning_block,
    resolve_artifact,
    update_learning_block,
)

from app.core.workspace_access import require_direct_canon_write

router = APIRouter(prefix="/api/book-studio", tags=["book-studio"])


@router.post("/books/{book_id}/compile", response_model=BookCompileResult)
def compile_book_endpoint(book_id: str) -> BookCompileResult:
    try:
        return compile_book(book_id)
    except BookStudioBookNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


@router.get("/books/{book_id}/artifacts/{artifact_path:path}")
def get_artifact(book_id: str, artifact_path: str) -> Response:
    try:
        path, media_type = resolve_artifact(book_id, artifact_path)
    except BookStudioPathTraversalError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)
        ) from error
    except BookStudioArtifactNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error

    return Response(
        content=path.read_bytes(),
        media_type=media_type,
        headers={"Content-Length": str(path.stat().st_size)},
    )


@router.get(
    "/scenes/{scene_id}/learning",
    response_model=LearningBlock,
)
def get_learning_block_endpoint(scene_id: str) -> LearningBlock:
    try:
        return LearningBlock(**get_learning_block(scene_id))
    except BookStudioSceneNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


@router.put(
    "/scenes/{scene_id}/learning",
    response_model=LearningBlock,
    dependencies=[Depends(require_direct_canon_write)],  # D11 (a)
)
def update_learning_block_endpoint(
    scene_id: str, update: LearningBlockUpdate
) -> LearningBlock:
    try:
        return LearningBlock(**update_learning_block(scene_id, update))
    except BookStudioSceneNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error

