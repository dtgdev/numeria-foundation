from fastapi import APIRouter, HTTPException, Query

from app.models import (
    CanonEntity,
    CanonIntegrity,
    CanonRelationship,
    CanonSummary,
)
from app.services import graph_service


router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.get("/summary", response_model=CanonSummary)
def graph_summary() -> CanonSummary:
    return graph_service.get_summary()


@router.get("/entities", response_model=list[CanonEntity])
def graph_entities(
    entity_type: str | None = Query(default=None, alias="type"),
) -> list[CanonEntity]:
    entities = graph_service.get_entities()

    if entity_type is None:
        return entities

    return [
        entity for entity in entities if entity.type == entity_type
    ]


@router.get(
    "/relationships",
    response_model=list[CanonRelationship],
)
def graph_relationships(
    relationship_type: str | None = Query(default=None, alias="type"),
) -> list[CanonRelationship]:
    relationships = graph_service.get_relationships()

    if relationship_type is None:
        return relationships

    return [
        relationship
        for relationship in relationships
        if relationship.type == relationship_type
    ]


@router.get("/integrity", response_model=CanonIntegrity)
def graph_integrity() -> CanonIntegrity:
    """Read-only Canon integrity report (Canon-Safe Story Workspace,
    plan rev 4, Phase 1): unreadable/malformed/incomplete entity files,
    duplicate ids, id/path mismatches, duplicate relationships, and
    Books with more than one Production. Nothing is repaired."""
    return graph_service.get_integrity()


# D2: both routes below answer 409 `ambiguous_id` (via the
# `AmbiguousEntityIdError` handler in app/main.py) when more than one
# file declares the requested id. Unique ids: 200, unchanged body.
# Missing ids: 404.
@router.get("/entity/{entity_id}", response_model=CanonEntity)
def graph_entity(entity_id: str) -> CanonEntity:
    entity = graph_service.get_entity(entity_id)

    if entity is None:
        raise HTTPException(
            status_code=404,
            detail="Canon entity not found",
        )

    return entity


@router.get("/entity/{entity_id}/neighbors")
def graph_entity_neighbors(entity_id: str) -> dict[str, object]:
    if graph_service.get_entity(entity_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Canon entity not found",
        )

    return graph_service.get_neighbors(entity_id)


@router.post("/refresh", response_model=CanonSummary)
def refresh_graph() -> CanonSummary:
    return graph_service.refresh().summary
