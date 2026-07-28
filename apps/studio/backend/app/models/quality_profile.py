"""Request/response models for `/api/quality-profile` (v1.4.0 --
"Artwork Quality Gate Foundation"). Read-only browse + governed-field
authoring for `ArtworkQualityProfile` Canon records, plus a "preview
resolved profile" endpoint that calls the exact same
`numeria_forge.quality.resolve_artwork_quality_profile()` the artwork
pipeline itself calls. Mirrors `app.models.composition_bible`'s own
shape field-for-field. No vocabulary endpoint needed here (unlike
Composition's `CompositionVocabulary`) -- `allowed_formats` has one
authoritative source, `numeria_forge.artwork.validation.
SUPPORTED_FORMATS`, exposed via a lightweight `QualityFormatsResponse`
instead.
"""

from __future__ import annotations

from pydantic import BaseModel


class QualityProfileSummary(BaseModel):
    id: str
    name: str
    status: str
    is_default: bool


class QualityProfileGovernedFields(BaseModel):
    """Every field `resolve_artwork_quality_profile()` reads, plus the
    governance flag (`is_default`) -- exactly the shape the Studio's
    "edit governed fields" form both reads from and writes back. No
    `description` field, unlike `CompositionBibleGovernedFields` --
    the spec's own example YAML carries none."""

    name: str
    is_default: bool = False
    minimum_width: int = 0
    minimum_height: int = 0
    allowed_formats: list[str] = []
    require_style_bible: bool = True
    require_appearance_bible: bool = True
    require_composition_bible: bool = True
    require_prompt_checksum: bool = True
    require_output_checksum: bool = True


class ResolvedArtworkQualityProfileModel(BaseModel):
    quality_profile_id: str
    name: str
    minimum_width: int
    minimum_height: int
    allowed_formats: list[str]
    require_style_bible: bool
    require_appearance_bible: bool
    require_composition_bible: bool
    require_prompt_checksum: bool
    require_output_checksum: bool
    version: str


class QualityProfileUsageItem(BaseModel):
    """One `ArtworkTake` that was actually evaluated against this
    Quality Profile, read from that take's own recorded
    `quality.quality_profile_id` provenance -- mirrors
    `CompositionBibleUsageItem` exactly, never a static "compatible
    with" claim. `status` is the take's own quality report status
    (`PASS`/`WARNING`/`FAIL`), not the take's approval status."""

    take_id: str
    label: str
    status: str
    evaluated_at: str | None = None


class QualityProfileDetail(BaseModel):
    id: str
    status: str
    is_default: bool
    fields: QualityProfileGovernedFields
    #: Present iff every governed field resolves cleanly -- absent
    #: (not an error response) while a Quality Profile is still being
    #: authored, mirroring `resolve_artwork_quality_profile()`'s own
    #: "usable mid-authoring" design.
    resolved: ResolvedArtworkQualityProfileModel | None = None
    #: `resolve_artwork_quality_profile()`'s own structural error
    #: message, when `resolved` is absent.
    resolution_error: str | None = None
    #: `ArtworkQualityProfileValidator`'s own semantic warnings for
    #: this one entity (missing name, invalid/ambiguous default,
    #: non-positive minimum dimension, unrecognized allowed_formats
    #: entry, non-boolean require flag, ...).
    validation_warnings: list[str] = []
    #: Which ArtworkTakes were actually evaluated against this
    #: profile. See `QualityProfileUsageItem`.
    usage: list[QualityProfileUsageItem] = []


class CreateQualityProfileRequest(BaseModel):
    fields: QualityProfileGovernedFields


class UpdateQualityProfileRequest(BaseModel):
    fields: QualityProfileGovernedFields


class QualityFormatsResponse(BaseModel):
    """The single authoritative list of output formats generation-time
    validation actually supports
    (`numeria_forge.artwork.validation.SUPPORTED_FORMATS`), exposed
    read-only so `QualityProfileStudio.tsx` never hand-maintains its
    own copy."""

    formats: list[str]
