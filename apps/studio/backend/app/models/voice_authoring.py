"""Request/response models for `/api/voice-authoring` (v0.65.0 --
"Canon Authoring Studio"). Mirrors `app/models/creator.py`'s existing
Draft/ValidationResult/Published shape where a new record is being
created, and adds a handful of narrower update/detail/action models
for the parts of this release that aren't "create a brand-new Canon
object" -- editing a Character's existing `voice:` block, editing an
existing `VoiceLine`'s fields, and the take generate/approve/reject/
publish actions `numeria_forge.voice.pipeline` already implements.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class VoiceBlock(BaseModel):
    """A Character's `voice:` block, verbatim -- see
    `docs/architecture/VOICE_CANON.md`."""

    archetype: str = ""
    age_impression: str = ""
    energy: str = ""
    pace: str = ""
    warmth: str = ""
    signature_line: str = ""
    pronunciation_notes: list[str] = Field(default_factory=list)
    sample_script: str = ""


class VoiceBlockUpdate(VoiceBlock):
    """Same shape as `VoiceBlock` -- a full replace, not a partial
    patch, since the whole block is small enough to always round-trip
    through one form. `VoiceValidator` (opt-in) already flags a block
    that's present but missing `signature_line`, so this model doesn't
    duplicate that check by requiring it here."""


class CreateVoiceLineRequest(BaseModel):
    character_id: str = Field(min_length=1)
    name: str | None = Field(default=None, max_length=150)
    script: str = Field(min_length=1, max_length=2000)
    fallback_text: str = Field(min_length=1, max_length=500)

    @field_validator("script", "fallback_text")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Value cannot be blank.")

        return normalized


class UpdateVoiceLineRequest(BaseModel):
    script: str | None = Field(default=None, max_length=2000)
    fallback_text: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=2000)
    line_slot: bool | None = None
    approval_status: str | None = None

    @field_validator("approval_status")
    @classmethod
    def validate_approval_status(cls, value: str | None) -> str | None:
        if value is None:
            return None

        if value not in ("draft", "approved"):
            raise ValueError(
                "approval_status must be 'draft' or 'approved'."
            )

        return value


class PublishedVoiceLine(BaseModel):
    id: str
    name: str
    path: str
    message: str


class VoiceTakeSummary(BaseModel):
    id: str
    name: str
    approval_status: str
    published: bool
    audio: dict[str, Any] = Field(default_factory=dict)
    validation: dict[str, Any] = Field(default_factory=dict)
    generation: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class VoiceLineDetail(BaseModel):
    id: str
    name: str
    character_id: str | None
    approval_status: str
    line_slot: bool
    script: str
    fallback_text: str
    provenance: dict[str, Any] = Field(default_factory=dict)
    supersedes: str | None = None
    audio_path: str = ""
    notes: str = ""
    takes: list[VoiceTakeSummary] = Field(default_factory=list)
    published_take_id: str | None = None


class GenerateAudioResponse(BaseModel):
    take_id: str
    audio_path: str
    duration_seconds: float
    validation_passed: bool
    validation_reasons: list[str] = Field(default_factory=list)


class RejectTakeRequest(BaseModel):
    reason: str = ""


class TakeActionResponse(BaseModel):
    id: str
    approval_status: str
    published: bool
    message: str
