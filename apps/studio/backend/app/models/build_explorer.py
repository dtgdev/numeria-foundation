from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.models import CanonEntity
from app.models.compiler import DependencyGraphEdge


class GeneratedAsset(BaseModel):
    """One file `GenerateMissingAssetsStage`/`CompileLessonsStage`
    writes under `build/` for a Canon entity. `content` is `None` when
    no compile has produced it yet -- `build/` doesn't exist, or this
    entity wasn't touched by the last incremental compile -- not an
    error, just "nothing generated here yet." (v0.32.0 -- "Visual
    Build Explorer")."""

    name: str
    path: str
    content: str | None = None


class BuildSceneSummary(BaseModel):
    id: str
    name: str
    summary: str | None = None
    readme: GeneratedAsset | None = None


class BuildBookSummary(BaseModel):
    id: str
    title: str
    series: str | None = None
    summary: str | None = None
    scene_count: int = 0


class BuildBookDetail(BuildBookSummary):
    readme: GeneratedAsset | None = None
    scenes: list[BuildSceneSummary] = Field(default_factory=list)


class BuildLessonSummary(BaseModel):
    id: str
    name: str
    grade_band: str | None = None
    concept_id: str | None = None


class BuildLessonDetail(BuildLessonSummary):
    lesson: GeneratedAsset | None = None
    teacher_guide: GeneratedAsset | None = None
    metadata: GeneratedAsset | None = None
    worksheet: GeneratedAsset | None = None
    practice_questions: GeneratedAsset | None = None
    challenge_problems: GeneratedAsset | None = None
    discussion_prompts: GeneratedAsset | None = None


class BuildHistoryEntry(BaseModel):
    """One row of Studio's own compile history (v0.32.0 -- "compare
    build outputs across versions"). A trimmed, persisted slice of
    `CompilationReport.to_dict()` -- see
    `CompilerService._record_history` -- appended after every real
    compile, not something `numeria_forge` itself tracks."""

    id: str
    compiled_at: str
    success: bool
    incremental: bool
    stages_executed: int
    duration_seconds: float | None = None
    error_count: int
    warning_count: int
    entity_counts: dict[str, int] = Field(default_factory=dict)
    relationship_count: int
    affected_entity_count: int | None = None
    git_commit: str | None = None


class BuildHistoryDelta(BaseModel):
    field: str
    before: Any
    after: Any


class BuildHistoryComparison(BaseModel):
    before: BuildHistoryEntry
    after: BuildHistoryEntry
    deltas: list[BuildHistoryDelta] = Field(default_factory=list)


class FullGraphResponse(BaseModel):
    """Every non-relationship Canon entity and every edge between them
    still in scope after that filter (v0.32.0 -- "explore generated
    knowledge graphs"). Distinct from v0.30.0's
    `DependencyGraphResponse`, which is scoped to one entity's
    ancestors/descendants -- this is the whole graph."""

    nodes: list[CanonEntity]
    edges: list[DependencyGraphEdge]


class CanonRevision(BaseModel):
    commit: str
    short_commit: str
    author: str
    date: str
    message: str


class CanonDiffFileChange(BaseModel):
    status: str
    path: str
    diff: str


class CanonDiffResponse(BaseModel):
    from_ref: str
    to_ref: str
    files: list[CanonDiffFileChange] = Field(default_factory=list)
