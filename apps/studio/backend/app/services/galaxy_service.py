"""Backend for `/api/galaxies` (Task 2 -- "Galaxy Canon System").
Thin read layer over `numeria_forge.galaxy.resolver`
(`list_galaxy_summaries`/`compute_exploration_state`) plus the three
governance actions `numeria_forge.galaxy.workflow` already implements
-- this service never re-derives exploration state or governance
rules itself, exactly the boundary every other Bible-pattern service
(`composition_bible_service.py`, `character_appearance_service.py`)
draws relative to its own resolver/workflow pair. `GalaxyWorkflowError`
is left to propagate uncaught -- the router (`app.routers.galaxy`)
catches it directly and reads its `.code`, mirroring
`app.routers.character_appearance`'s own `AppearanceWorkflowError`
handling exactly.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.galaxy import GalaxyValidator
from numeria_forge.galaxy import compute_exploration_state, list_galaxy_summaries
from numeria_forge.galaxy import workflow as galaxy_workflow

from app.core import repository_root
from app.models.galaxy import GalaxyDetailModel, GalaxySummaryModel
from app.services import graph_service

GalaxyWorkflowError = galaxy_workflow.GalaxyWorkflowError


class GalaxyNotFoundError(LookupError):
    """No `Galaxy` exists with the requested id or slug."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _find_by_id_or_slug(canon: Canon, identifier: str):  # noqa: ANN201
    for entity in canon.by_type("Galaxy"):
        if entity.id == identifier or entity.data.get("slug") == identifier:
            return entity
    return None


def _warnings_for(entity_id: str, canon: Canon) -> list[str]:
    result = GalaxyValidator().validate(ValidationContext(canon=canon))
    return [
        diagnostic.message
        for diagnostic in result.diagnostics
        if f"'{entity_id}'" in diagnostic.message
    ]


def _detail_for(entity_id: str, data: dict[str, Any], canon: Canon) -> GalaxyDetailModel:
    slug = str(data.get("slug") or "")
    visual = data.get("visual_identity") or {}
    anchor = data.get("camera_anchor") or {}

    return GalaxyDetailModel(
        galaxy_id=entity_id,
        slug=slug,
        name=str(data.get("name") or ""),
        display_name=str(data.get("display_name") or ""),
        description=str(data.get("description") or ""),
        branch=str(data.get("branch") or ""),
        primary_color=str(visual.get("primary_color") or ""),
        secondary_color=str(visual.get("secondary_color") or ""),
        camera_anchor_x=anchor.get("x"),
        camera_anchor_y=anchor.get("y"),
        default_zoom=data.get("default_zoom"),
        created=str(data.get("created") or ""),
        constellations=list(data.get("constellations") or []),
        future_expansion=list(data.get("future_expansion") or []),
        status=str(data.get("status") or ""),
        exploration_state=compute_exploration_state(slug, canon=canon) if slug else "unexplored",
        version=str(data.get("version") or ""),
        previous_revision_id=data.get("previous_revision_id"),
        validation_warnings=_warnings_for(entity_id, canon),
    )


class GalaxyService:
    def list_galaxies(self) -> list[GalaxySummaryModel]:
        canon = CanonLoader().load(_knowledge_root())

        return [
            GalaxySummaryModel(
                galaxy_id=summary.galaxy_id,
                slug=summary.slug,
                name=summary.name,
                display_name=summary.display_name,
                status=summary.status,
                exploration_state=summary.exploration_state,
                version=summary.version,
            )
            for summary in list_galaxy_summaries(canon=canon)
        ]

    def get_galaxy(self, identifier: str) -> GalaxyDetailModel:
        canon = CanonLoader().load(_knowledge_root())
        entity = _find_by_id_or_slug(canon, identifier)

        if entity is None:
            raise GalaxyNotFoundError(f"No Galaxy found with id or slug '{identifier}'.")

        return _detail_for(entity.id, entity.data, canon)

    def approve_galaxy(self, galaxy_id: str) -> GalaxyDetailModel:
        entity = galaxy_workflow.approve_galaxy(
            knowledge_root=_knowledge_root(), galaxy_id=galaxy_id
        )
        graph_service.refresh()
        canon = CanonLoader().load(_knowledge_root())
        return _detail_for(entity.id, entity.data, canon)

    def publish_galaxy(self, galaxy_id: str) -> GalaxyDetailModel:
        entity = galaxy_workflow.publish_galaxy(
            knowledge_root=_knowledge_root(), galaxy_id=galaxy_id
        )
        graph_service.refresh()
        canon = CanonLoader().load(_knowledge_root())
        return _detail_for(entity.id, entity.data, canon)

    def create_revision(self, galaxy_id: str) -> GalaxyDetailModel:
        entity = galaxy_workflow.create_revision(
            knowledge_root=_knowledge_root(), galaxy_id=galaxy_id
        )
        graph_service.refresh()
        canon = CanonLoader().load(_knowledge_root())
        return _detail_for(entity.id, entity.data, canon)


galaxy_service = GalaxyService()
