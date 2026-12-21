"""Response/request models for `/api/character-dna` (v2.7.1 --
"Character DNA Studio UI"). Mirrors `app.models.character_appearance`'s
own shape field-for-field: every field here traces directly to a real
`numeria_forge.character_dna` resolver/readiness/workflow field, never
a frontend-invented one. The four field groups
(`CanonIdentityFields`/`BiologicalVisualFields`/`ClothingIdentityFields`/
`PersonalityDnaFields`) match the PRD's own Task 2 section split
exactly, even though on disk the governed YAML still uses five nested
blocks (`identity`/`biology`/`appearance`/`clothing`/`personality`) --
`BiologicalVisualFields` is a Studio-only combination of `biology` +
`appearance` into the one "Biological and visual identity" editor
section the PRD asks for; the service layer is what splits it back
into two blocks on write.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class CharacterOption(BaseModel):
    id: str
    name: str


class CanonIdentityFields(BaseModel):
    canonical_name: str = ""
    alias: str = ""
    hero_title: str = ""
    role: str = ""
    mathematical_domain: str = ""
    galaxy: str = ""
    constellation: str = ""
    mathematical_symbol: str = ""
    core_mission: str = ""
    archetype: str = ""


class BiologicalVisualFields(BaseModel):
    species: str = ""
    gender: str = ""
    ethnicity: str = ""
    age_category: str = ""
    approximate_age: str = ""
    distinctive_features: list[str] = Field(default_factory=list)
    height: str = ""
    body_build: str = ""
    skin_tone: str = ""
    hair_color: str = ""
    hair_style: str = ""
    eye_color: str = ""
    facial_hair: str = ""


class ClothingIdentityFields(BaseModel):
    signature_outfit: str = ""
    primary_colors: list[str] = Field(default_factory=list)
    secondary_colors: list[str] = Field(default_factory=list)
    footwear: str = ""
    accessories: list[str] = Field(default_factory=list)
    symbols: list[str] = Field(default_factory=list)
    jewelry: list[str] = Field(default_factory=list)
    cape: str = ""
    hat: str = ""
    weapons: list[str] = Field(default_factory=list)
    mathematical_artifact: str = ""


class PersonalityDnaFields(BaseModel):
    core_personality: str = ""
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    leadership_style: str = ""
    speech_style: str = ""
    humor: str = ""
    emotional_tone: str = ""
    motivation: str = ""
    fear: str = ""
    greatest_goal: str = ""


class CharacterDnaGovernedFields(BaseModel):
    name: str = ""
    character_id: str = ""
    identity: CanonIdentityFields = Field(default_factory=CanonIdentityFields)
    biological_visual: BiologicalVisualFields = Field(default_factory=BiologicalVisualFields)
    clothing: ClothingIdentityFields = Field(default_factory=ClothingIdentityFields)
    personality: PersonalityDnaFields = Field(default_factory=PersonalityDnaFields)


class ApprovalModel(BaseModel):
    approved_by: str
    approved_at: str
    revision: int
    change_summary: str


class LockedFieldModel(BaseModel):
    """One of the ten Task-2 `LOCKED_FIELDS` -- always present in
    `CharacterDnaDetail.locked_fields` regardless of lock state, so
    the Studio can render every governed field the same way and only
    add a lock badge/explanation when `identity_locked` is true."""

    block: str
    field: str
    label: str
    value: str


class ExistingDefaultModel(BaseModel):
    id: str
    name: str


class DnaReadinessModel(BaseModel):
    """Rendered directly from `numeria_forge.character_dna.readiness.
    compute_dna_readiness()` -- no second score computed here or in
    the frontend. `next_action` is deterministic: the first entry of
    `missing`, or a "fully ready" message when empty."""

    identity_pct: int
    appearance_pct: int
    clothing_pct: int
    personality_pct: int
    voice_defaults_status: str
    generation_ready_pct: int
    missing: list[str]
    next_action: str


class DownstreamIntegrationStatus(BaseModel):
    """One real system's current DNA-consumption state. Computed from
    actual codebase wiring (see `docs/architecture/CHARACTER_DNA.md`
    "Task 3" and "Declined, with reasons"), identical for every
    `CharacterDna` record -- never fabricated per-record, and never
    marked `"Active"` for a system this release didn't actually wire
    up."""

    label: str
    status: str  # "Active" | "Partial" | "Not connected"
    detail: str


class CharacterDnaRevisionSummary(BaseModel):
    id: str
    status: str
    revision: int
    is_default: bool
    approval: ApprovalModel | None = None


class CharacterDnaDetail(BaseModel):
    id: str
    character_id: str
    character_name: str
    status: str
    is_default: bool
    revision: int
    previous_revision_id: str | None
    approval: ApprovalModel | None
    fields: CharacterDnaGovernedFields
    locked_fields: list[LockedFieldModel]
    identity_locked: bool
    validation_warnings: list[str]
    existing_default: ExistingDefaultModel | None
    readiness: DnaReadinessModel
    downstream_integration: list[DownstreamIntegrationStatus]
    #: A safe, read-only JSON preview of this record's raw governed
    #: data -- powers "View Canon Record" without depending on a
    #: local filesystem path (PRD Task 4: "Do not depend on a local
    #: filesystem path in production UI").
    raw_data: dict


class CreateCharacterDnaRequest(BaseModel):
    character_id: str
    name: str | None = None


class UpdateCharacterDnaRequest(BaseModel):
    fields: CharacterDnaGovernedFields


class ApproveCharacterDnaRequest(BaseModel):
    #: Ignored (A7): the approval is recorded as the signed-in session.
    approved_by: str | None = None
    change_summary: str | None = None
    make_default: bool | None = None


class CreateDnaRevisionRequest(BaseModel):
    reason: str | None = None
    #: Ignored (A7): recorded as the signed-in session.
    approved_by: str | None = None


class ApprovalDiagnosticModel(BaseModel):
    code: str
    message: str


class CharacterDnaVocabulary(BaseModel):
    species: list[str]
    gender: list[str]
    ethnicity: list[str]
    age_category: list[str]
    # v2.8.0 -- "Character DNA Structured Authoring". Nine more
    # picker option sets -- see numeria_forge.character_dna.vocabulary's
    # own v2.8.0 docstring for why these exist and why they are
    # deliberately NOT enforced by the resolver or (yet) the validator.
    body_build: list[str]
    skin_tone: list[str]
    eye_color: list[str]
    hair_color: list[str]
    hair_style: list[str]
    clothing_archetype: list[str]
    leadership_style: list[str]
    speech_style: list[str]
    humor_level: list[str]
