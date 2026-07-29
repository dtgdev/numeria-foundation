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

