"""Request/response models for `/api/artwork-style` (v1.1.0 --
"Artwork Style Bible Foundation"). Read-only browse + governed-field
authoring for `StyleBible` Canon records, plus a "preview resolved
style" endpoint that calls the exact same
`numeria_forge.style.resolve_style_bible()` the artwork pipeline
itself calls -- Studio and the real generation pipeline can never
disagree about what a Style Bible resolves to. No image generation
here, per spec.
"""

from __future__ import annotations

from pydantic import BaseModel


class ColorPaletteModel(BaseModel):
    primary: list[str] = []


class TargetAgeModel(BaseModel):
    min: int | None = None
    max: int | None = None


class StyleBibleSummary(BaseModel):
    id: str
    name: str
    status: str
    style_family: str | None = None
    is_default: bool


class StyleBibleGovernedFields(BaseModel):
    """Every field `resolve_style_bible()` reads, plus the optional
    enrichment fields (`humor`/`target_age`/`description`) -- exactly
    the shape the Studio's "edit governed fields" form both reads from
    and writes back."""

    name: str
    style_family: str = ""
    color_palette: ColorPaletteModel = ColorPaletteModel()
    line_style: str = ""
    lighting: str = ""
    rendering: str = ""
    camera: str = ""
    humor: str | None = None
    target_age: TargetAgeModel | None = None
    description: str | None = None


class ResolvedStyleModel(BaseModel):
    style_bible_id: str
    name: str
    style_family: str
    color_palette_primary: list[str]
    line_style: str
    lighting: str
    rendering: str
    camera: str
    humor: str | None
    target_age_min: int | None
    target_age_max: int | None
    version: str


class StyleBibleUsageItem(BaseModel):
    """One `ArtworkTake` that was actually generated with this Style
    Bible, read from that take's own recorded
    `generation.style_bible_id` provenance -- never a static
    "compatible with" claim, always real usage computed from real
    Canon data (Bible-unification pass, following v1.1.0)."""

    take_id: str
    label: str
    approval_status: str
    published: bool


class StyleBibleDetail(BaseModel):
    id: str
    status: str
    is_default: bool
    fields: StyleBibleGovernedFields
    #: Present iff every governed field resolves cleanly -- absent
    #: (not an error response) while a Style Bible is still being
    #: authored, mirroring `resolve_style_bible()`'s own "usable
    #: mid-authoring" design.
    resolved: ResolvedStyleModel | None = None
    #: `resolve_style_bible()`'s own structural error message, when
    #: `resolved` is absent.
    resolution_error: str | None = None
    #: `StyleBibleValidator`'s own semantic warnings for this one
    #: entity (unrecognized vocabulary, invalid/duplicated palette
    #: color) -- separate from `resolution_error`, since a Style
    #: Bible can resolve cleanly and still carry a quality warning.
    validation_warnings: list[str] = []
    #: Bible-unification pass: which ArtworkTakes actually used this
    #: Style Bible. See `StyleBibleUsageItem`.
    usage: list[StyleBibleUsageItem] = []


class CreateStyleBibleRequest(BaseModel):
    fields: StyleBibleGovernedFields


class UpdateStyleBibleRequest(BaseModel):
    fields: StyleBibleGovernedFields
