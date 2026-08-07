"""v4.35.0 -- "Scene Context & Assisted Story Direction".

Models for the Story Director's Help Me flow: a deterministic finding
names exactly one authorable Canon field; the assist endpoint returns
a *proposal* for that field (AI-drafted for prose fields, derived for
reference fields); the apply endpoint validates the accepted value
against deterministic rules before ever touching `knowledge/`. AI
suggests, the human accepts, validation gates the write.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SceneContextField = Literal[
    "learning.learning_objective",
    "learning.mathematical_focus",
    "learning.misconception",
    "atmosphere",
    "location",
    # v4.38.0 -- "Contextual Writing Workflow": the manuscript itself.
    # Same targeted-write + validate-before-persist contract; the
    # assist variant drafts chapter prose from the scene's real Canon
    # context (never from a restated idea).
    "draft",
]


class SceneAssistRequest(BaseModel):
    field: SceneContextField


class SceneAssistResponse(BaseModel):
    scene_id: str
    field: SceneContextField
    # Text fields propose a string; atmosphere proposes
    # {time_of_day, weather, mood[]}; location proposes {id}.
    suggestion: Any
    # The real Canon context the proposal was grounded in -- shown to
    # the creator as "Based on: ..." (honest provenance, never
    # invented).
    based_on: list[str] = Field(default_factory=list)
    # "ai" for model-drafted prose; "derived" for deterministic
    # reference proposals (e.g. the book's established setting). The
    # UI must label the two differently.
    source: Literal["ai", "derived"]
    model: str | None = None


class SceneContextApplyRequest(BaseModel):
    field: SceneContextField
    value: Any


class SceneContextApplyResponse(BaseModel):
    scene_id: str
    field: SceneContextField
    applied: bool
    diagnostics: list[str] = Field(default_factory=list)
