"""Request/response models for `/api/scene-planning` (v1.6.0 -- "Scene
Planning Foundation"). Mirrors `app.models.character_reference_set`'s
own shape: a governed-fields form, a resolved-specification readout,
diagnostics, and usage -- plus one shape none of the prior Bible/
reference Studios needed, `StoryTimelineEntry`/`StoryTimelineResponse`,
since a ScenePlan's whole point is participating in an *ordered*
sequence for one Book, not standing alone the way a Style/Appearance/
Composition/Quality/Reference record does.
"""

from __future__ import annotations

from pydantic import BaseModel


class BookOption(BaseModel):
    id: str
    title: str


class SceneOption(BaseModel):
    id: str
    name: str


class CharacterOption(BaseModel):
    id: str
    name: str


class LocationOption(BaseModel):
    id: str
    name: str


class LearningObjectiveOption(BaseModel):
    id: str
    name: str


class ConceptOption(BaseModel):
    id: str
    name: str


class ScenePlanGovernedFields(BaseModel):
    name: str
    book_id: str
    sequence: int
    purpose: str
    scene_id: str | None = None
    summary: str = ""
    characters: list[str] = []
    location_id: str | None = None
    educational_objectives: list[str] = []
    concepts: list[str] = []
    required_outputs: list[str] = []
    transition: str | None = None
    estimated_duration_seconds: int | None = None
    notes: str = ""


class ScenePlanSummary(BaseModel):
    id: str
    name: str
    status: str
    book_id: str
    book_title: str
    sequence: int
    purpose: str
    required_outputs: list[str]


class ResolvedScenePlanModel(BaseModel):
    scene_plan_id: str
    book_id: str
    sequence: int
    name: str
    purpose: str
    summary: str
    scene_id: str | None
    characters: list[str]
    location_id: str | None
    educational_objectives: list[str]
    concepts: list[str]
    narrative_beat: str | None
    required_outputs: list[str]
    transition: str | None
    estimated_duration_seconds: int | None
    notes: str
    version: str


class ScenePlanDiagnostic(BaseModel):
    severity: str
    code: str
    message: str


class ScenePlanUsageItem(BaseModel):
    take_id: str
    take_type: str
    label: str
    approval_status: str
    published: bool


class ScenePlanDetail(BaseModel):
    id: str
    status: str
    fields: ScenePlanGovernedFields
    resolved: ResolvedScenePlanModel | None
    resolution_error: str | None
    diagnostics: list[ScenePlanDiagnostic]
    usage: list[ScenePlanUsageItem]


class CreateScenePlanRequest(BaseModel):
    fields: ScenePlanGovernedFields


class UpdateScenePlanRequest(BaseModel):
    fields: ScenePlanGovernedFields


class StoryTimelineEntry(BaseModel):
    scene_plan_id: str
    sequence: int
    name: str
    purpose: str
    scene_id: str | None
    narrative_beat: str | None
    required_outputs: list[str]
    transition: str | None
    estimated_duration_seconds: int | None


class StoryTimelineResponse(BaseModel):
    book_id: str
    book_title: str
    entries: list[StoryTimelineEntry]
    resolution_error: str | None = None
