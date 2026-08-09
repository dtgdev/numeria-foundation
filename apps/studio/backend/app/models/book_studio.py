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


class LearningVocabularyEntry(BaseModel):
    """One `{term, definition}` pair -- the same shape
    `EducationalCompletenessValidator` (v4.31.0) requires for a
    Scene's `learning.vocabulary` list to count as authored."""

    term: str = ""
    definition: str = ""


class LearningBlock(BaseModel):
    """A Scene's `learning:` block, verbatim -- see
    `numeria_forge/domain/canon/validation/education.py`. Deliberately
    only the four fields `EducationalCompletenessValidator` actually
    checks (`mathematical_focus`, `learning_objective`,
    `misconception`, `vocabulary`) -- `ChapterLearning`'s three extra
    client-side fields (`discovery_moment`, `key_takeaway`,
    `real_world_connection`) are read-only display polish today, not
    part of the governed completeness model, so this write surface
    doesn't invent an editor for fields nothing requires yet."""

    mathematical_focus: str = ""
    learning_objective: str = ""
    misconception: str = ""
    vocabulary: list[LearningVocabularyEntry] = Field(default_factory=list)


class LearningBlockUpdate(LearningBlock):
    """Same shape as `LearningBlock` -- a full replace, not a partial
    patch, mirroring `VoiceBlockUpdate`'s own reasoning: the whole
    block is small enough to always round-trip through one form."""
