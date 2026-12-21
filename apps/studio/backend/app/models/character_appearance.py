"""Request/response models for `/api/character-appearance` (v1.2.0 --
"Character Appearance Bible"). Read-only browse + governed-field
authoring for `CharacterAppearance` Canon records, plus a "preview
resolved appearance" endpoint that calls the exact same
`numeria_forge.appearance.resolve_character_appearance()` the artwork
pipeline itself calls -- Studio and the real generation pipeline can
never disagree about what an Appearance Bible resolves to. Mirrors
`app.models.artwork_style`'s own shape field-for-field; the one
structural difference is that a CharacterAppearance always belongs to
exactly one Character (`character_id` on the summary/governed fields),
where a StyleBible is Foundation-wide.
"""

from __future__ import annotations

from pydantic import BaseModel


class CharacterOption(BaseModel):
    """A minimal Character reference for the Studio's "which Character
    is this Appearance Bible for" picker -- id/name only, not a full
    Character record."""

    id: str
    name: str


class CharacterAppearanceSummary(BaseModel):
    id: str
    name: str
    status: str
    character_id: str
    character_name: str
    #: True iff this is the one unambiguous CANON CharacterAppearance
    #: for `character_id` -- mirrors StyleBibleSummary's own
    #: `is_default`, scoped per-Character instead of Foundation-wide.
    is_default: bool


class DiversityAttributesFields(BaseModel):
    """v1.6.8 -- "Character Diversity Attributes". The optional
    `diversity_attributes` block: `hair_texture`/`body_type` are the
    two original closed-vocabulary sub-fields (see
    `CharacterAppearanceVocabulary` below for the picker source);
    `disability_traits`/`cultural_signifiers` are open freeform lists,
    the same "accessories/forbidden" reasoning -- lived human
    experience of disability and cultural dress is too varied, and too
    personal, for a fixed enum. Every sub-field empty/absent is exactly
    equivalent to no `diversity_attributes` block at all -- the service
    only writes this block to disk when at least one sub-field is set.

    v1.9.0 -- "Character Diversity Attributes" (extension) adds two
    more closed-vocabulary sub-fields (`eye_shape`, `age_range`) and
    eight open freeform *scalar* sub-fields (`hair_style`/
    `hair_length`/`nose_profile`/`lips`/`jaw_shape`/`cheekbones`/
    `freckles`/`facial_hair`) -- richer, structured appearance detail
    for representing a diverse cast, still entirely optional."""

    hair_texture: str = ""
    body_type: str = ""
    disability_traits: list[str] = []
    cultural_signifiers: list[str] = []
    #: v1.9.0 -- closed vocabulary.
    eye_shape: str = ""
    age_range: str = ""
    #: v1.9.0 -- open freeform.
    hair_style: str = ""
    hair_length: str = ""
    nose_profile: str = ""
    lips: str = ""
    jaw_shape: str = ""
    cheekbones: str = ""
    freckles: str = ""
    facial_hair: str = ""


class CharacterAppearanceGovernedFields(BaseModel):
    """Every field `resolve_character_appearance()` reads, plus the
    optional enrichment fields (`accessories`/`forbidden`/
    `description`) -- exactly the shape the Studio's "edit governed
    fields" form both reads from and writes back."""

    name: str
    character_id: str = ""
    hair: str = ""
    eyes: str = ""
    face_shape: str = ""
    build: str = ""
    height: str = ""
    skin_tone: str = ""
    smile: str = ""
    expression_range: list[str] = []
    accessories: list[str] = []
    forbidden: list[str] = []
    description: str | None = None
    #: v1.6.8 -- "Character Diversity Attributes". See
    #: `DiversityAttributesFields`'s own docstring.
    diversity_attributes: DiversityAttributesFields = DiversityAttributesFields()


class ResolvedDiversityAttributesModel(BaseModel):
    hair_texture: str | None
    body_type: str | None
    disability_traits: list[str]
    cultural_signifiers: list[str]
    #: v1.9.0 -- "Character Diversity Attributes" (extension).
    eye_shape: str | None = None
    age_range: str | None = None
    hair_style: str | None = None
    hair_length: str | None = None
    nose_profile: str | None = None
    lips: str | None = None
    jaw_shape: str | None = None
    cheekbones: str | None = None
    freckles: str | None = None
    facial_hair: str | None = None


class ResolvedAppearanceModel(BaseModel):
    appearance_id: str
    character_id: str
    name: str
    hair: str
    eyes: str
    face_shape: str
    build: str
    height: str
    skin_tone: str
    smile: str
    expression_range: list[str]
    accessories: list[str]
    forbidden: list[str]
    description: str | None
    version: str
    #: `None` iff the resolved Appearance carries no
    #: `diversity_attributes` block at all -- see
    #: `numeria_forge.appearance.ResolvedDiversityAttributes`'s own
    #: docstring.
    diversity: ResolvedDiversityAttributesModel | None = None


class ApprovalModel(BaseModel):
    """v1.8.0 -- "Character Appearance Approval & Publishing
    Workflow". Read-only surface of a `CharacterAppearance`'s
    `approval` audit block -- written by `numeria_forge.appearance.
    approve_appearance()` the moment this revision transitions DRAFT
    -> CANON, never edited by hand. Absent (the whole model, not just
    its fields) on a Draft that has never been approved."""

    approved_by: str
    approved_at: str
    revision: int
    change_summary: str


class ApprovalDiagnosticModel(BaseModel):
    """One reason Approve would currently refuse this Appearance
    Bible -- mirrors `numeria_forge.appearance.ApprovalDiagnostic`
    field-for-field."""

    code: str
    message: str


class CharacterAppearanceRevisionSummary(BaseModel):
    """One entry in an Appearance Bible's revision history -- AC-8's
    "previous revisions remain accessible via version history"
    surfaced as a single ordered list."""

    id: str
    status: str
    revision: int
    is_default: bool
    approval: ApprovalModel | None = None


class ApproveCharacterAppearanceRequest(BaseModel):
    #: Ignored (A7): the approval is recorded as the signed-in session.
    approved_by: str | None = None
    change_summary: str | None = None
    #: v1.8.1 -- "Approve & Publish / Replace Default" (AC-11/AC-12).
    #: `None` (default): decide automatically, per
    #: `numeria_forge.appearance.approve_appearance()`'s own docstring
    #: -- the first CANON Appearance Bible for a Character always
    #: becomes its default (AC-11), no user action required. `True`/
    #: `False`: the Studio's explicit replace-default prompt answer
    #: (AC-12), for when `CharacterAppearanceDetail.existing_default`
    #: was non-null and the user was asked to decide.
    make_default: bool | None = None


class IdentityLockModel(BaseModel):
    """v1.6.8 -- "Character Diversity Attributes". Read-only surface
    of a `CharacterAppearance`'s `identity_lock` block -- auto-written
    by `artwork.pipeline.publish_take()` the first time a take built
    from this Appearance goes live, never edited by hand or through
    this Studio. `None` (the whole model, not just its fields) when
    the Appearance has never been locked."""

    locked: bool
    checksum: str
    locked_at: str
    locked_by_take_id: str


class CharacterAppearanceVocabulary(BaseModel):
    """The single authoritative controlled vocabulary for the
    `diversity_attributes` block's two closed-vocabulary sub-fields
    (`numeria_forge.appearance.vocabulary.DIVERSITY_ATTRIBUTE_VOCABULARY`),
    exposed read-only so `CharacterAppearanceStudio.tsx` never
    hand-maintains its own copy of allowed values -- mirrors
    `CompositionVocabulary`'s own shape and reasoning exactly."""

    fields: dict[str, list[str]]


class CharacterAppearanceUsageItem(BaseModel):
    """One `ArtworkTake` that was actually generated with this
    Appearance Bible, read from that take's own recorded
    `generation.appearance_id` provenance -- mirrors
    `StyleBibleUsageItem` exactly, never a static "compatible with"
    claim."""

    take_id: str
    label: str
    approval_status: str
    published: bool


class ExistingDefaultModel(BaseModel):
    """v1.8.1 -- "Approve & Publish / Replace Default" (AC-12).
    Surfaces `numeria_forge.appearance.DefaultConflict` on a DRAFT
    Appearance's detail response: the Character's *other* current
    CANON default, when approving this Draft would need a decision
    about it. `None` on `CharacterAppearanceDetail.existing_default`
    means no decision is needed at all -- either the Character has no
    default yet (AC-11 will just apply automatically), or the
    existing default is this very Draft's own previous revision (the
    default carries over automatically, no prompt needed either)."""

    id: str
    name: str


class CharacterAppearanceDetail(BaseModel):
    id: str
    status: str
    is_default: bool
    #: v1.8.0 -- "Character Appearance Approval & Publishing
    #: Workflow". `1` for a brand-new Appearance Bible, incremented by
    #: `create_revision()` each time an already-CANON one is revised.
    revision: int = 1
    #: `None` for revision 1 of a fresh Appearance Bible; otherwise
    #: the id of the CANON record this one revises.
    previous_revision_id: str | None = None
    #: `None` until this revision has been approved at least once.
    approval: ApprovalModel | None = None
    fields: CharacterAppearanceGovernedFields
    #: Present iff every governed field resolves cleanly -- absent
    #: (not an error response) while an Appearance Bible is still
    #: being authored, mirroring `resolve_character_appearance()`'s
    #: own "usable mid-authoring" design.
    resolved: ResolvedAppearanceModel | None = None
    #: `resolve_character_appearance()`'s own structural error
    #: message, when `resolved` is absent.
    resolution_error: str | None = None
    #: `CharacterAppearanceValidator`'s own semantic warnings for this
    #: one entity (missing governed field, unrecognized `height`,
    #: duplicated list entry) -- separate from `resolution_error`,
    #: since an Appearance Bible can resolve cleanly and still carry a
    #: quality warning.
    validation_warnings: list[str] = []
    #: Which ArtworkTakes actually used this Appearance Bible. See
    #: `CharacterAppearanceUsageItem`.
    usage: list[CharacterAppearanceUsageItem] = []
    #: `None` iff this Appearance's identity has never been locked.
    #: See `IdentityLockModel`'s own docstring.
    identity_lock: IdentityLockModel | None = None
    #: v1.8.1 -- "Approve & Publish / Replace Default" (AC-12).
    #: Non-null only while `status == "DRAFT"` and approving would
    #: require a replace-default decision -- see
    #: `ExistingDefaultModel`'s own docstring.
    existing_default: ExistingDefaultModel | None = None


class CreateCharacterAppearanceRequest(BaseModel):
    fields: CharacterAppearanceGovernedFields


class UpdateCharacterAppearanceRequest(BaseModel):
    fields: CharacterAppearanceGovernedFields
