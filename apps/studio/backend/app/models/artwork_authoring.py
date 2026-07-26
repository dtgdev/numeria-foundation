"""Request/response models for `/api/artwork-authoring` (v0.65.0 --
"Canon Authoring Studio"). Mirrors `app/models/creator.py`'s existing
Draft/Published shape for creating a brand-new `Artwork` record, plus
narrower update/detail/action models for editing an existing record's
prompt/metadata, attaching an asset file, and the review/approve
workflow (`approval_status` + `portrait_slot`, the same two-field
split `ARTWORK_PIPELINE.md` established at v0.52.0).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

ARTWORK_CATEGORIES = (
    "turnaround",
    "expression",
    "pose",
    "palette",
    "costume",
    "prop",
)


class CreateArtworkRequest(BaseModel):
    character_id: str = Field(min_length=1)
    category: str
    name: str | None = Field(default=None, max_length=150)
    source_prompt: str = Field(default="", max_length=3000)
    notes: str = Field(default="", max_length=2000)
    supersedes: str | None = None

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in ARTWORK_CATEGORIES:
            raise ValueError(
                "category must be one of: "
                + ", ".join(ARTWORK_CATEGORIES)
            )

        return value


class UpdateArtworkRequest(BaseModel):
    category: str | None = None
    source_prompt: str | None = Field(default=None, max_length=3000)
    generation_metadata: dict[str, Any] | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str | None) -> str | None:
        if value is None:
            return None

        if value not in ARTWORK_CATEGORIES:
            raise ValueError(
                "category must be one of: "
                + ", ".join(ARTWORK_CATEGORIES)
            )

        return value


class PublishedArtwork(BaseModel):
    id: str
    name: str
    path: str
    message: str


class ArtworkDetail(BaseModel):
    id: str
    name: str
    character_id: str | None
    category: str
    approval_status: str
    portrait_slot: bool
    source_prompt: str = ""
    generation_metadata: dict[str, Any] = Field(default_factory=dict)
    supersedes: str | None = None
    image_path: str = ""
    notes: str = ""


class RejectArtworkRequest(BaseModel):
    reason: str = ""


class PortraitSlotRequest(BaseModel):
    enabled: bool


class ArtworkActionResponse(BaseModel):
    id: str
    approval_status: str
    portrait_slot: bool
    message: str


class AttachAssetResponse(BaseModel):
    id: str
    image_path: str
    message: str
