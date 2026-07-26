"""Response models for `/api/book-studio` (v0.71.0 -- "Book Studio").

Deliberately the only two models this release needs: every page's
resolution status (Scene/SceneArtwork/ArtworkTake/Narration/PageLayout
references) is already fully visible client-side through the entity
graph `useStudio()` already loads (`BookPage`/`SceneArtwork`/
`Narration`/`PageLayout` all carry embedded `{id: ...}` pointers) --
the same "no new endpoint needed, the graph already has it" shape
`ArtworkStudio`'s own read-only view established at v0.54.0. The one
thing the client graph genuinely can't produce on its own is actually
running a compile, so `BookCompileResult` is the only real response
shape this module contributes.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class BookCompileDiagnostic(BaseModel):
    severity: str
    code: str
    message: str


class BookCompileResult(BaseModel):
    book_id: str
    success: bool
    diagnostics: list[BookCompileDiagnostic] = Field(default_factory=list)
    artifact_paths: list[str] = Field(default_factory=list)
