"""Backend for Book Studio (v0.71.0 -- "Book Studio").

Deliberately thin, mirroring the reasoning in
`app/models/book_studio.py`: page-level resolution status is already
fully visible client-side through the entity graph, and
scene-illustration images are already served by v0.66.0's
`/api/media/artwork-take/{id}` -- an `ArtworkTake` is an `ArtworkTake`
regardless of whether it fulfills a character `Artwork` slot or a
`SceneArtwork` requirement, so no new media-serving code is needed for
those. This module adds only the two things the client graph genuinely
can't produce on its own:

1. Actually running `numeria_forge.books.compile_book()` for one Book.
2. Serving the real files that compile writes to
   `build/books/<book_id>/` (`book.html`, `pages/*.html`, `book.pdf`,
   `manifest.json`, `assets/scene-artwork/*.png`) -- genuine compiler
   *output*, not a Canon entity's own field, so `/api/media` (which
   only ever reads a Canon record's own field-named file) is
   deliberately not reused for this.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.books import BookCompositionError
from numeria_forge.books import compile_book as _compile_book
from numeria_forge.books.manuscript import (
    compile_manuscript as _compile_manuscript,
    is_manuscript_book as _is_manuscript_book,
)
from numeria_forge.knowledge import CanonicalKnowledgeModel

from app.core.canon_writes import rewrite_record
from app.core import repository_root
from app.models.book_studio import (
    BookCompileDiagnostic,
    BookCompileResult,
    LearningBlockUpdate,
)
from app.services import graph_service
from app.services.creator_service import load_yaml_mapping

#: Matches `numeria_forge.compiler.stages.compile_books.BOOKS_BUCKET`
#: -- the real bucket name `CompileBooksStage` itself writes under
#: `build/`, so a compile triggered from Book Studio and a compile
#: triggered by `forge compile`/Build Studio's "Run Compile" always
#: land in the exact same place.
BOOKS_BUCKET = "books"


class BookStudioBookNotFoundError(LookupError):
    """Raised when `book_id` doesn't resolve to a `Book` entity, or
    that `Book` has no `page_ids` yet -- nothing to compile."""


class BookStudioArtifactNotFoundError(LookupError):
    """Raised when a requested artifact file doesn't exist on disk --
    most often because this book hasn't been compiled yet, or was
    compiled with a `formats` set that excluded it."""


class BookStudioPathTraversalError(RuntimeError):
    """Raised when a requested artifact path would resolve outside
    this book's own `build/books/<book_id>/` directory."""


class BookStudioSceneNotFoundError(LookupError):
    """No Scene exists with the requested id -- raised by the
    Learning Model read/write endpoints below."""


def _build_directory() -> Path:
    return repository_root() / "build" / BOOKS_BUCKET


def _dump_yaml(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _scene_entity_path(scene_id: str) -> Path:
    entity = graph_service.get_entity(scene_id)

    if entity is None or entity.type != "Scene":
        raise BookStudioSceneNotFoundError(
            f"No Scene found with id '{scene_id}'."
        )

    return repository_root() / entity.path


# -------------------------------------------- Learning Model (v5.4.0)
#
# "Book Creation Flow": the Learning Model editing gap `ProductionWorkflowCard`
# has declined since v5.2.0 ("No Learning Model editing surface exists
# yet in Numeria Studio") closes here. Same shape as
# `voice_authoring_service.update_voice_block()` -- a direct
# read-modify-write against the Scene's own `entity.yaml`, not a new
# governed-write module in numeria_forge, since a Scene's `learning:`
# block is exactly as small and self-contained as a Character's
# `voice:` block was. `graph_service.refresh()` after every write, so
# `useStudio()` and every Studio surface built on it see the change
# immediately -- the same convention every other Studio authoring
# service already follows.


def get_learning_block(scene_id: str) -> dict[str, Any]:
    data = load_yaml_mapping(_scene_entity_path(scene_id))
    block = data.get("learning")
    return block if isinstance(block, dict) else {}


def update_learning_block(
    scene_id: str, update: LearningBlockUpdate
) -> dict[str, Any]:
    path = _scene_entity_path(scene_id)
    data = load_yaml_mapping(path)
    data["learning"] = update.model_dump()
    rewrite_record(path, _dump_yaml(data), data.get("id"))
    graph_service.refresh()
    return data["learning"]


def compile_book(book_id: str) -> BookCompileResult:
    """Resolve, compose, and render `book_id` for real -- the exact
    same `compile_book()` entry point `CompileBooksStage` and
    `forge book compile` both call, so a Book Studio compile, a full
    `forge compile`, and the CLI always agree on output."""

    root = repository_root()
    model = CanonicalKnowledgeModel.build_from_root(root / "knowledge")

    # v4.40.0 -- same routing contract as `forge book compile`:
    # `page_ids` books -> picture-book pipeline; Scene-draft books
    # (Story Architect model) -> manuscript compile. Book Studio's
    # Compile button now works for text-complete drafted books.
    book_entity = model.query.get(book_id)

    try:
        if (
            book_entity is not None
            and book_entity.type == "Book"
            and _is_manuscript_book(book_entity)
        ):
            result = _compile_manuscript(
                query=model.query,
                book_id=book_id,
                output_root=_build_directory(),
            )
        else:
            result = _compile_book(
                query=model.query,
                book_id=book_id,
                output_root=_build_directory(),
            )
    except BookCompositionError as error:
        raise BookStudioBookNotFoundError(str(error)) from error

    book_directory = _build_directory() / book_id
    artifact_paths = [
        str(path.relative_to(book_directory)) for path in result.written_paths
    ]

    return BookCompileResult(
        book_id=result.book_id,
        success=result.success,
        diagnostics=[
            BookCompileDiagnostic(
                severity=diagnostic.severity.value,
                code=diagnostic.code,
                message=diagnostic.message,
            )
            for diagnostic in result.diagnostics
        ],
        artifact_paths=artifact_paths,
    )


_MEDIA_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".pdf": "application/pdf",
    ".json": "application/json",
    ".png": "image/png",
}


def resolve_artifact(book_id: str, artifact_path: str) -> tuple[Path, str]:
    """Resolve one compiled artifact under this book's own
    `build/books/<book_id>/` directory, guarding against
    `artifact_path` escaping it (`../`-style traversal) -- the same
    defensive shape `media_service._safe_join` already established for
    Canon-record media paths, applied here to compiler output paths."""

    book_directory = (_build_directory() / book_id).resolve()
    requested = (book_directory / artifact_path).resolve()

    try:
        requested.relative_to(book_directory)
    except ValueError as error:
        raise BookStudioPathTraversalError(
            f"'{artifact_path}' resolves outside book '{book_id}''s "
            "own build directory."
        ) from error

    if not requested.is_file():
        raise BookStudioArtifactNotFoundError(
            f"No compiled artifact '{artifact_path}' found for book "
            f"'{book_id}' -- run a compile first."
        )

    media_type = _MEDIA_TYPES.get(requested.suffix.lower(), "application/octet-stream")
    return requested, media_type
