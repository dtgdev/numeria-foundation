"""v4.39.0 -- "Hero Identity Studio". Targeted, validated edits to a
Character's governed identity fields -- the same
validate-before-persist contract as scene_context (v4.35): nothing
writes until deterministic validation passes, and only the named
field changes."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

HeroIdentityField = Literal[
    "title",
    "role",
    "species",
    "age_range",
    "galaxy",
    "presence.motto",
]


class HeroIdentityApplyRequest(BaseModel):
    field: HeroIdentityField
    value: Any


class HeroIdentityApplyResponse(BaseModel):
    character_id: str
    field: HeroIdentityField
    applied: bool
    diagnostics: list[str] = Field(default_factory=list)


class HeroIdentityVocabularyResponse(BaseModel):
    """The governed vocabularies the editor renders -- served from the
    backend so frontend and validator can never drift."""

    age_ranges: list[str]
    galaxies: list[str]
