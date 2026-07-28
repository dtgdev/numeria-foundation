"""Request/response models for `/api/artwork-authoring` (v0.65.0 --
"Canon Authoring Studio"; extended in v0.67.0 -- "Artwork Generation
Pipeline"). Mirrors `app/models/creator.py`'s existing Draft/Published
shape for creating a brand-new `Artwork` record, plus narrower
update/detail/action models for editing an existing record's
prompt/metadata, attaching an asset file, and the review/approve
workflow (`approval_status` + `portrait_slot`, the same two-field
split `ARTWORK_PIPELINE.md` established at v0.52.0).

v0.67.0 adds the ArtworkTake generate/review/approve/publish models,
mirroring `app/models/voice_authoring.py`'s own VoiceTake models
(`VoiceTakeSummary`, `GenerateAudioResponse`, `RejectTakeRequest`,
`TakeActionResponse`) field-for-field -- `image` in place of `audio`,
otherwise identical shape, since both packages solve the same
generate -> review -> approve -> publish problem for two media types.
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


class ArtworkTakeSummary(BaseModel):
    id: str
    name: str
    approval_status: str
    published: bool
    image: dict[str, Any] = Field(default_factory=dict)
    validation: dict[str, Any] = Field(default_factory=dict)
    generation: dict[str, Any] = Field(default_factory=dict)
    #: v1.4.0 -- "Artwork Quality Gate Foundation". Whatever `quality:`
    #: block this take carries (status PASS/WARNING/FAIL + per-check
    #: detail) -- read straight from the take's own Canon data, empty
    #: `{}` when no Quality Profile existed to evaluate this take
    #: against (a take generated before this release, or in a
    #: Foundation with no Quality Profile authored yet). Never
    #: recomputed here -- see `evaluate_artwork_take_quality()` for
    #: the one action endpoint that actually re-evaluates.
    quality: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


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
    takes: list[ArtworkTakeSummary] = Field(default_factory=list)
    published_take_id: str | None = None


class GenerateArtworkResponse(BaseModel):
    take_id: str
    image_path: str
    width: int
    height: int
    validation_passed: bool
    validation_reasons: list[str] = Field(default_factory=list)


class RejectTakeRequest(BaseModel):
    reason: str = ""


class TakeActionResponse(BaseModel):
    id: str
    approval_status: str
    published: bool
    message: str


class RejectArtworkRequest(BaseModel):
    reason: str = ""


class EvaluateQualityRequest(BaseModel):
    #: An explicit ArtworkQualityProfile id to evaluate against.
    #: Omitted (`None`) auto-resolves the Foundation's one
    #: unambiguous default profile -- mirrors
    #: `evaluate_artwork_take()`'s own `quality_profile_id` parameter.
    quality_profile_id: str | None = None


class QualityReportResponse(BaseModel):
    """v1.4.0 -- "Artwork Quality Gate Foundation". The freshly
    computed `QualityReport`, as a plain dict (`status`, `checks[]`,
    `quality_profile_id`, `evaluated_at`, ...) -- passed through from
    `numeria_forge.quality.QualityReport.to_dict()` unmodified, the
    same "Studio visualizes Canon, never reinvents it" discipline this
    Foundation's own backend already follows everywhere else."""

    take_id: str
    report: dict[str, Any] = Field(default_factory=dict)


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
