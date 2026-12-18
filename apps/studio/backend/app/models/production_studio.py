"""Request/response models for `/api/production-studio` (v0.85.0 --
"Production Foundation"; stage list extended by v1.6.0 -- "Scene
Planning Foundation").

A `Production` entity's own authored fields (id/name/book) are already
fully visible client-side through the entity graph `useStudio()` loads
once for the whole app -- the same "no new read endpoint needed, the
graph already has it" shape `animation_studio`'s own models module
established at v0.84.0. This module covers only what the client graph
genuinely can't produce on its own: creating a Production (id
assignment + the formal HAS_PRODUCTION edge) and resolving its
Scenes/Story/Artwork/Voice/Animation status -- a live computation over
four other pipelines' own Canon state, not something sitting in any
one entity's fields. `stages` is generic (`name`/`state`/
`diagnostics`), so this module needed no shape change at all when
v1.6.0 added the `"scenes"` stage -- only `resolve_production()`
itself changed.
"""

from __future__ import annotations

from pydantic import BaseModel


class ProductionDiagnostic(BaseModel):
    severity: str
    code: str
    message: str


class ProductionSummary(BaseModel):
    id: str
    name: str
    book_id: str
    # canon-write-integrity gap G2: set when the Book already had a
    # Production. Several are allowed; they are never borrowed or merged.
    warnings: list[str] = []


class ProductionStageStatus(BaseModel):
    name: str
    state: str
    diagnostics: list[ProductionDiagnostic]


class ProductionStatus(BaseModel):
    production_id: str
    book_id: str
    name: str
    stages: list[ProductionStageStatus]
    graph_diagnostics: list[ProductionDiagnostic]
    overall_ready: bool
    overall_percent: int


class ProductionActionModel(BaseModel):
    id: str
    label: str
    reason: str


class ProductionPlanResponse(BaseModel):
    production_id: str
    current_stage: str
    completion_percent: int
    recommended_actions: list[ProductionActionModel]
    available_actions: list[ProductionActionModel]
    blocked_actions: list[ProductionActionModel]
    diagnostics: list[ProductionDiagnostic]


class DepartmentSummaryModel(BaseModel):
    """One department's (story/artwork/voice) roll-up across every
    Scene in a Book -- real counts and a real percentage, never a
    fabricated figure (v5.0.0, "Production Pipeline";
    `numeria_forge.production.scene_pipeline.DepartmentSummary`)."""

    name: str
    ready_count: int
    total_count: int
    started: bool
    percent: int
    ready: bool


class SceneProductionStatusModel(BaseModel):
    """One Scene's Story/Artwork/Voice status, resolved directly from
    Canon -- never through a Book/BookPage (works for both picture-book
    and manuscript Books; see `scene_pipeline.resolve_scene_
    production()`)."""

    scene_id: str
    book_id: str
    title: str
    story: str
    artwork: str
    voice: str
    diagnostics: list[ProductionDiagnostic]
    #: v8.0.0 -- "Creative Story Studio". True when at least one
    #: published SceneArtwork for this Scene was generated from an
    #: earlier content revision than the Scene carries right now --
    #: see `scene_pipeline.SceneProductionStatus.artwork_stale`.
    artwork_stale: bool = False


class BookDepartmentProgressResponse(BaseModel):
    """A Book's Scene-native Story/Artwork/Voice progress -- the v5.0.0
    Production Pipeline Dashboard's data source. Works for *any* Book
    shape (picture-book or Story-Architect manuscript), unlike
    `ProductionStatus.stages`, which only resolves for a picture-book
    Production (see `scene_pipeline.py`'s own module docstring for the
    manuscript-book blindness gap this endpoint fixes)."""

    book_id: str
    scenes: list[SceneProductionStatusModel]
    departments: list[DepartmentSummaryModel]


class ReleaseGateModel(BaseModel):
    name: str
    required: bool
    passed: bool
    reason: str


class ReleaseReadinessResponse(BaseModel):
    """The v5.0.0 Release Ceremony's readiness snapshot: Story (always
    required), Artwork/Voice (required only if started), and
    Canon-valid. `ready` is `True` only if every required gate passed."""

    production_id: str
    book_id: str
    gates: list[ReleaseGateModel]
    ready: bool
    #: v8.0.0 -- "Creative Story Studio". Every past release recorded
    #: on this Production (oldest first) -- version, timestamp, who
    #: released it, gate results, and the per-Scene revision/artwork
    #: snapshot pinned at that moment. `[]` for a never-released
    #: Production. Read-only history, unshaped here (mirrors
    #: `release.ReleaseReadiness.release_history`'s own raw-dict
    #: shape) since Studio only ever displays it, never edits it.
    release_history: list[dict] = []

