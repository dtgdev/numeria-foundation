"""Request/response models for `/api/composition-bible` (v1.3.0 --
"Composition Bible Foundation"). Read-only browse + governed-field
authoring for `CompositionBible` Canon records, plus a "preview
resolved composition" endpoint that calls the exact same
`numeria_forge.composition.resolve_composition_bible()` the artwork
pipeline itself calls, and a "vocabulary" endpoint that exposes
`numeria_forge.composition.vocabulary`'s single authoritative
controlled-vocabulary source so the frontend never hand-maintains its
own copy of allowed values. Mirrors `app.models.artwork_style`/
`app.models.character_appearance`'s own shape field-for-field. No
image generation here, per spec.
"""

from __future__ import annotations

from pydantic import BaseModel


class CompositionBibleSummary(BaseModel):
    id: str
    name: str
    status: str
    is_default: bool


class CompositionBibleGovernedFields(BaseModel):
    """Every field `resolve_composition_bible()` reads, plus the
    optional enrichment field (`description`) and the governance flag
    (`is_default`) -- exactly the shape the Studio's "edit governed
    fields" form both reads from and writes back."""

    name: str
    is_default: bool = False
    camera_distance: str = ""
    camera_angle: str = ""
    subject_placement: str = ""
    reading_direction: str = ""
    focus_strategy: str = ""
    background_complexity: str = ""
    foreground_density: str = ""
    negative_space: str = ""
    visual_emphasis: str = ""
    page_orientation: str = ""
    text_safe_area: str = ""
    horizon_position: str = ""
    depth_layers: list[str] = []
    target_use: list[str] = []
    description: str | None = None


class ResolvedCompositionBibleModel(BaseModel):
    composition_bible_id: str
    name: str
    camera_distance: str
    camera_angle: str
    subject_placement: str
    reading_direction: str
    focus_strategy: str
    background_complexity: str
    foreground_density: str
    negative_space: str
    visual_emphasis: str
    page_orientation: str
    text_safe_area: str
    horizon_position: str
    depth_layers: list[str]
    target_use: list[str]
    version: str


class CompositionBibleUsageItem(BaseModel):
    """One `ArtworkTake` that was actually generated with this
    Composition Bible, read from that take's own recorded
    `generation.composition_bible_id` provenance -- mirrors
    `StyleBibleUsageItem`/`CharacterAppearanceUsageItem` exactly,
    never a static "compatible with" claim."""

    take_id: str
    label: str
    approval_status: str
    published: bool


class CompositionBibleDetail(BaseModel):
    id: str
    status: str
    is_default: bool
    fields: CompositionBibleGovernedFields
    #: Present iff every governed field resolves cleanly -- absent
    #: (not an error response) while a Composition Bible is still
    #: being authored, mirroring `resolve_composition_bible()`'s own
    #: "usable mid-authoring" design.
    resolved: ResolvedCompositionBibleModel | None = None
    #: `resolve_composition_bible()`'s own structural error message,
    #: when `resolved` is absent.
    resolution_error: str | None = None
    #: `CompositionBibleValidator`'s own semantic warnings for this
    #: one entity (unrecognized vocabulary, invalid/ambiguous default,
    #: invalid depth-layer ordering, empty/unsupported target_use,
    #: incompatible text-safe-area/page-orientation, ...) -- separate
    #: from `resolution_error`, since a Composition Bible can resolve
    #: cleanly and still carry a quality warning.
    validation_warnings: list[str] = []
    #: Which ArtworkTakes actually used this Composition Bible. See
    #: `CompositionBibleUsageItem`.
    usage: list[CompositionBibleUsageItem] = []


class CreateCompositionBibleRequest(BaseModel):
    fields: CompositionBibleGovernedFields


class UpdateCompositionBibleRequest(BaseModel):
    fields: CompositionBibleGovernedFields


class CompositionVocabulary(BaseModel):
    """The single authoritative controlled vocabulary
    (`numeria_forge.composition.vocabulary.FULL_VOCABULARY`), exposed
    read-only so `CompositionBibleStudio.tsx` never hand-maintains its
    own copy of allowed values -- the v1.3.0 spec's own "Python and
    TypeScript do not rely on separately hand-maintained vocabulary
    lists" requirement."""

    fields: dict[str, list[str]]
