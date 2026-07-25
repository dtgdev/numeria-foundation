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


class BuildEntityRef(BaseModel):
    """A lightweight pointer to another Canon entity -- just enough
    for a UI to display a name/type and navigate there (v0.47.0 --
    "Scene Explorer"). Deliberately not the full `CanonEntity`: the
    frontend already holds the full entity graph via `/api/graph/
    entities` (`useStudio()`), so `onOpenEntity` only ever needs
    `id`/`type` to select the entity and switch to its home studio --
    see `StudioApplication.tsx`."""

    id: str
    name: str
    type: str


class BuildSceneCardSummary(BaseModel):
    id: str
    name: str
    book: BuildEntityRef | None = None


class BuildSceneCardDetail(BuildSceneCardSummary):
    characters_present: list[BuildEntityRef] = Field(default_factory=list)
    concepts_taught: list[BuildEntityRef] = Field(default_factory=list)
    setting: BuildEntityRef | None = None
    lesson: BuildEntityRef | None = None

    emotional_beat: str | None = None
    dialogue_objective: str | None = None
    visual_action: str | None = None
    animation_cues: list[str] = Field(default_factory=list)
    misconception_addressed: str | None = None
    transition_to_lesson: str | None = None
    video_adaptation: str | None = None

    # Names of the seven production fields above that are still empty
    # in the Canon -- a validation/completeness indicator computed
    # directly off the Scene's own data, independent of whether a
    # compile has run.
    missing_fields: list[str] = Field(default_factory=list)

    readme: GeneratedAsset | None = None
    scene_production_card: GeneratedAsset | None = None


class BuildShotSummary(BaseModel):
    """One row of a Scene's storyboard/timeline (v0.50.0 --
    "Production Planning Studio"). Deliberately timeline-shaped, not
    table-shaped -- `shot_number`/`duration_seconds`/`camera_framing`
    are exactly the fields `PRODUCTION_PLANNING_EXPANSION.md`
    identifies as what a duration-proportional timeline or storyboard
    grid needs. See `BuildShotDetail` for the full inspect-shot view."""

    id: str
    name: str
    shot_number: int | None = None
    camera_framing: str | None = None
    duration_seconds: float | None = None
    transition: str | None = None
    focus_character: BuildEntityRef | None = None
    has_dialogue: bool = False


class BuildShotDetail(BuildShotSummary):
    scene: BuildEntityRef | None = None
    sequence: BuildEntityRef | None = None
    motion: str | None = None
    dialogue_reference: str | None = None
    assets_used: list[BuildEntityRef] = Field(default_factory=list)
    readme: GeneratedAsset | None = None
    production_element: GeneratedAsset | None = None


class BuildPageSummary(BaseModel):
    """One row of a Scene's page spread (v0.50.0). `page_number` and
    `panel_count` are about reading order and layout, not time -- the
    page-spread reader groups these side by side, the direct visual
    analog `PRODUCTION_PLANNING_EXPANSION.md` recommends over a table
    or timeline."""

    id: str
    name: str
    page_number: int | None = None
    layout: str | None = None
    panel_count: int | None = None


class BuildPageDetail(BuildPageSummary):
    scene: BuildEntityRef | None = None
    illustration_prompt: str | None = None
    reading_flow: str | None = None
    page_turn: str | None = None
    readme: GeneratedAsset | None = None
    production_element: GeneratedAsset | None = None


class BuildSequenceSummary(BaseModel):
    """A Sequence has no top-level Studio view of its own -- per
    `PRODUCTION_PLANNING_EXPANSION.md` it's the *container* for a
    Scene's Shot timeline, not a separate browsing surface. Embedded
    directly into `BuildProductionSceneDetail` as the timeline's
    header metadata (pacing/transitions/emotional_arc)."""

    id: str
    name: str
    pacing: str | None = None
    transitions: str | None = None
    emotional_arc: str | None = None


class BuildProductionSceneSummary(BaseModel):
    """One row of the Production Planning Studio's entry-point
    overview table (v0.50.0) -- the landing view the user's journey
    starts from: "Scene overview -> open storyboard -> ...". `category`
    mirrors the dialogue-heavy/action-heavy/concept-demonstration/
    transition/emotional-anchor classification v0.49.0 used to decide
    each Scene's production density -- see `_SCENE_CATEGORY` below.
    Real classification the content was generated from, not invented
    metadata; `None` for any Scene authored before that classification
    existed."""

    id: str
    name: str
    book: BuildEntityRef | None = None
    category: str | None = None
    shot_count: int = 0
    page_count: int = 0
    has_sequence: bool = False
    asset_count: int = 0


class BuildProductionSceneDetail(BuildProductionSceneSummary):
    sequence: BuildSequenceSummary | None = None
    shots: list[BuildShotSummary] = Field(default_factory=list)
    pages: list[BuildPageSummary] = Field(default_factory=list)


class BuildAssetSummary(BaseModel):
    """One row of the Asset table (v0.50.0) -- per
    `PRODUCTION_PLANNING_EXPANSION.md`, twelve Assets with real reuse
    fan-out is exactly what a sortable/filterable table is for, with
    `used_by_count` as the lightweight reuse indicator instead of a
    force-directed graph."""

    id: str
    name: str
    asset_type: str | None = None
    reusable: bool = False
    used_by_count: int = 0


class BuildAssetDetail(BuildAssetSummary):
    description: str | None = None
    sound_cue: str | None = None
    used_by: list[BuildEntityRef] = Field(default_factory=list)
    readme: GeneratedAsset | None = None
    production_element: GeneratedAsset | None = None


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
