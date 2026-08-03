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
    rather than overwriting deliberate choices.

    v4.8.3 -- `max_length` raised from 2000 to 20000. `brief` was
    originally sized for short rewrite instructions (Title/Opening/
    Dialogue Co-Pilot briefs run well under 500 chars), but
    `VoiceCoPilotPanel`'s "Refine Voice Story" and `RefineCoPilotPanel`
    both legitimately concatenate the *entire* manuscript/transcript
    text into `brief` ("Text/Transcript to rewrite: ..."), since that's
    a natural-language rewrite instruction, not a partially-filled
    entity field -- `partial`'s "fill the gaps, don't overwrite"
    semantics don't fit a "rewrite this text" task. Any manuscript or
    dictated transcript beyond ~1800 characters (a few paragraphs) hit
    this cap and 422'd with no usable error surfaced to the person
    beyond "Couldn't reach the AI backend." 20000 chars comfortably
    covers a full picture-book scene or chapter with headroom, while
    still bounding pathological input."""

    entity_type: AiEntityType
    brief: str = Field(min_length=3, max_length=20000)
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
