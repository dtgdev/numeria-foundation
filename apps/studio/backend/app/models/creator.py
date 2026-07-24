from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class CanonDiagnostic(BaseModel):
    """One finding from the real Canon Validation Engine
    (`numeria_forge.domain.canon.validation`), run against a draft
    in-memory via `app.services.canon_validation.validate_draft`
    (v0.30.0 -- "Canon Authoring"). Distinct from the plain `errors`/
    `warnings` string lists every `*ValidationResult` below already
    had: those are authoring-UX checks specific to each creator flow
    (e.g. "give this character a personality"); this is what the same
    validators `forge validate`/`forge compile` run would actually
    say about the draft."""

    severity: str
    code: str
    message: str
    location: str | None = None


class CharacterDraft(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    nickname: str | None = Field(default=None, max_length=100)
    role: str = Field(min_length=2, max_length=100)
    summary: str = Field(min_length=10, max_length=2000)
    personality: list[str] = Field(default_factory=list)
    power: str = Field(min_length=5, max_length=1000)
    educational_mission: str = Field(min_length=10, max_length=2000)
    color_theme: str | None = Field(default=None, max_length=100)
    artwork_prompt: str | None = Field(default=None, max_length=3000)

    @field_validator(
        "name",
        "role",
        "summary",
        "power",
        "educational_mission",
    )
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Value cannot be blank.")

        return normalized

    @field_validator(
        "nickname",
        "color_theme",
        "artwork_prompt",
    )
    @classmethod
    def normalize_optional_text(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class CharacterValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    proposed_id: str | None = None
    proposed_path: str | None = None
    diagnostics: list[CanonDiagnostic] = Field(default_factory=list)


class PublishedCharacter(BaseModel):
    id: str
    name: str
    path: str
    message: str


class RelationshipDraft(BaseModel):
    type: str = Field(min_length=2, max_length=100)
    source: str = Field(min_length=3, max_length=100)
    target: str = Field(min_length=3, max_length=100)
    summary: str | None = Field(default=None, max_length=2000)

    @field_validator("type", "source", "target")
    @classmethod
    def normalize_required_relationship_text(
        cls,
        value: str,
    ) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Value cannot be blank.")

        return normalized

    @field_validator("summary")
    @classmethod
    def normalize_relationship_summary(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class RelationshipValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    proposed_id: str | None = None
    proposed_path: str | None = None
    diagnostics: list[CanonDiagnostic] = Field(default_factory=list)


class PublishedRelationship(BaseModel):
    id: str
    type: str
    source: str
    target: str
    path: str
    message: str


class ConceptDraft(BaseModel):
    """v0.30.0 -- "Canon Authoring": the Concept editor."""

    name: str = Field(min_length=2, max_length=100)
    summary: str = Field(min_length=10, max_length=2000)
    formal_definition: str = Field(min_length=10, max_length=2000)
    kid_friendly_definition: str = Field(min_length=10, max_length=2000)
    real_world_examples: list[str] = Field(default_factory=list)
    related_concepts: list[str] = Field(default_factory=list)

    @field_validator(
        "name",
        "summary",
        "formal_definition",
        "kid_friendly_definition",
    )
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Value cannot be blank.")

        return normalized


class ConceptValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    proposed_id: str | None = None
    proposed_path: str | None = None
    diagnostics: list[CanonDiagnostic] = Field(default_factory=list)


class PublishedConcept(BaseModel):
    id: str
    name: str
    path: str
    message: str


class SceneDraft(BaseModel):
    """v0.30.0 -- "Canon Authoring": the Story/Scene editor. "Story"
    has no literal Canon entity type (see
    `docs/architecture/FORGE_COMPILER.md`'s note on
    `GenerateMissingAssetsStage`) -- Scene is the real narrative unit
    this drives, matching how `forge compile` and `StoryStudio.tsx`
    already treat Scene as the working type."""

    name: str = Field(min_length=2, max_length=150)
    summary: str = Field(min_length=10, max_length=2000)
    book: str | None = Field(default=None, max_length=100)
    participants: list[str] = Field(default_factory=list)
    concepts: list[str] = Field(default_factory=list)

    @field_validator("name", "summary")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Value cannot be blank.")

        return normalized

    @field_validator("book")
    @classmethod
    def normalize_book(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class SceneValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    proposed_id: str | None = None
    proposed_path: str | None = None
    diagnostics: list[CanonDiagnostic] = Field(default_factory=list)


class PublishedScene(BaseModel):
    id: str
    name: str
    path: str
    message: str
