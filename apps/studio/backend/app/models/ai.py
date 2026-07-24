from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

AiEntityType = Literal["Character", "Concept", "Scene", "Relationship"]


class AiDraftRequest(BaseModel):
    """v0.31.0 -- "AI-Assisted Authoring" (Phase 3): a request to draft
    field values for one of the four entity types Phase 2's creator
    flows already know how to validate/publish. `partial` carries
    whatever the person has already typed into the form -- keyed by
    the same field names as `CharacterDraft`/`ConceptDraft`/
    `SceneDraft`/`RelationshipDraft` -- so the assistant fills gaps
    rather than overwriting deliberate choices."""

    entity_type: AiEntityType
    brief: str = Field(min_length=3, max_length=2000)
    partial: dict[str, Any] = Field(default_factory=dict)


class AiDraftResponse(BaseModel):
    draft: dict[str, Any]
    rationale: str
    context_entities: list[str] = Field(default_factory=list)


class AiStatusResponse(BaseModel):
    """Lets the frontend show *why* AI drafting is unavailable instead
    of only discovering it from a failed POST -- Transparent per
    docs/architecture/AI_ARCHITECTURE.md."""

    configured: bool
    model: str | None = None
    detail: str
