from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CanonEntity(BaseModel):
    id: str
    type: str
    name: str
    path: str
    data: dict[str, Any] = Field(default_factory=dict)


class CanonRelationship(BaseModel):
    id: str
    type: str
    source: str
    target: str
    path: str
    data: dict[str, Any] = Field(default_factory=dict)


class CanonSummary(BaseModel):
    entities: int
    relationships: int
    entity_types: dict[str, int]
    relationship_types: dict[str, int]


class CanonLoadIssue(BaseModel):
    """One entity file the loader could not turn into a graph record.

    Canon-Safe Story Workspace (plan rev 4, Phase 1): files that cannot be
    read, cannot be parsed, lack an id/type, or (for relationships) lack a
    source/target id are reported here instead of failing the whole graph
    load or being skipped silently.
    """

    path: str
    category: str  # unreadable | malformed | missing_id | missing_endpoint
    message: str


class CanonDuplicateId(BaseModel):
    """An id declared by more than one entity file (never resolved)."""

    id: str
    paths: list[str]


class CanonIdPathMismatch(BaseModel):
    id: str
    path: str
    directory_id: str


class CanonDuplicateRelationship(BaseModel):
    type: str
    source: str
    target: str
    relationship_ids: list[str]
    paths: list[str]


class CanonMultipleProductions(BaseModel):
    book_id: str
    production_ids: list[str]


class CanonIntegrity(BaseModel):
    """Read-only integrity findings for one Canon load. Nothing here is
    ever repaired, merged, or resolved by the Studio."""

    load_issues: list[CanonLoadIssue] = Field(default_factory=list)
    duplicate_ids: list[CanonDuplicateId] = Field(default_factory=list)
    id_path_mismatches: list[CanonIdPathMismatch] = Field(default_factory=list)
    duplicate_relationships: list[CanonDuplicateRelationship] = Field(
        default_factory=list
    )
    multiple_productions: list[CanonMultipleProductions] = Field(
        default_factory=list
    )


class CanonGraph(BaseModel):
    entities: list[CanonEntity]
    relationships: list[CanonRelationship]
    summary: CanonSummary
    integrity: CanonIntegrity = Field(default_factory=CanonIntegrity)
