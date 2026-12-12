from __future__ import annotations

from functools import lru_cache

from app.core import load_canon
from app.models import (
    CanonEntity,
    CanonGraph,
    CanonIntegrity,
    CanonRelationship,
    CanonSummary,
)


class AmbiguousEntityIdError(LookupError):
    """D2 (plan rev 4): an id declared by more than one entity file.

    Never resolved to one of the files. `app/main.py` maps this to
    HTTP 409 `ambiguous_id` with every declaring path, so every caller of
    `graph_service.get_entity()` -- routers and services alike -- surfaces
    the ambiguity instead of silently using whichever file sorted first.
    """

    def __init__(self, entity_id: str, paths: list[str]) -> None:
        super().__init__(
            f"{entity_id} is declared by more than one entity file."
        )
        self.entity_id = entity_id
        self.paths = paths


class GraphService:
    @staticmethod
    @lru_cache(maxsize=1)
    def graph() -> CanonGraph:
        return load_canon()

    def refresh(self) -> CanonGraph:
        self.graph.cache_clear()
        return self.graph()

    def get_summary(self) -> CanonSummary:
        return self.graph().summary

    def get_entities(self) -> list[CanonEntity]:
        return self.graph().entities

    def get_relationships(self) -> list[CanonRelationship]:
        return self.graph().relationships

    def get_integrity(self) -> CanonIntegrity:
        return self.graph().integrity

    def ambiguous_paths(self, entity_id: str) -> list[str]:
        """Every path declaring `entity_id` when more than one file does
        (entities and relationships alike); empty when unique/missing."""
        for duplicate in self.graph().integrity.duplicate_ids:
            if duplicate.id == entity_id:
                return list(duplicate.paths)
        return []

    def get_entity(self, entity_id: str) -> CanonEntity | None:
        """The single entity declaring `entity_id`, or None when missing.

        Raises `AmbiguousEntityIdError` when more than one file declares
        the id -- never returns whichever file happens to sort first.
        """
        paths = self.ambiguous_paths(entity_id)
        if paths:
            raise AmbiguousEntityIdError(entity_id, paths)

        return next(
            (
                entity
                for entity in self.graph().entities
                if entity.id == entity_id
            ),
            None,
        )

    def get_neighbors(self, entity_id: str) -> dict[str, object]:
        graph = self.graph()

        relationships = [
            relationship
            for relationship in graph.relationships
            if relationship.source == entity_id
            or relationship.target == entity_id
        ]

        neighbor_ids = {
            relationship.target
            if relationship.source == entity_id
            else relationship.source
            for relationship in relationships
        }

        neighbors = [
            entity
            for entity in graph.entities
            if entity.id in neighbor_ids
        ]

        return {
            "entity_id": entity_id,
            "neighbors": neighbors,
            "relationships": relationships,
        }


graph_service = GraphService()
