"""Backend for `/api/constellations` (Task 3 -- "Constellation
Framework"). Thin read layer over `numeria_forge.constellation.
resolver` (`list_constellation_summaries`) plus the three governance
actions `numeria_forge.constellation.workflow` already implements --
mirrors `galaxy_service.py`'s own boundary exactly.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from numeria_forge.constellation import list_constellation_summaries
from numeria_forge.constellation import workflow as constellation_workflow
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.constellation import ConstellationValidator
from numeria_forge.domain.canon.validation.context import ValidationContext

from app.core import repository_root
from app.models.constellation import ConstellationDetailModel, ConstellationSummaryModel
from app.services import graph_service

ConstellationWorkflowError = constellation_workflow.ConstellationWorkflowError


class ConstellationNotFoundError(LookupError):
    """No `Constellation` exists with the requested id or slug."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _find_by_id_or_slug(canon: Canon, identifier: str):  # noqa: ANN201
    for entity in canon.by_type("Constellation"):
        if entity.id == identifier or entity.data.get("slug") == identifier:
            return entity
    return None


def _warnings_for(entity_id: str, canon: Canon) -> list[str]:
    result = ConstellationValidator().validate(ValidationContext(canon=canon))
    return [
        diagnostic.message
        for diagnostic in result.diagnostics
        if f"'{entity_id}'" in diagnostic.message
    ]


def _detail_for(entity_id: str, data: dict[str, Any], canon: Canon) -> ConstellationDetailModel:
    anchor = data.get("camera_anchor") or {}

    return ConstellationDetailModel(
        constellation_id=entity_id,
        slug=str(data.get("slug") or ""),
        galaxy=str(data.get("galaxy") or ""),
        name=str(data.get("name") or ""),
        display_name=str(data.get("display_name") or ""),
        description=str(data.get("description") or ""),
        camera_anchor_x=anchor.get("x"),
        camera_anchor_y=anchor.get("y"),
        created=str(data.get("created") or ""),
        themes=list(data.get("themes") or []),
        status=str(data.get("status") or ""),
        version=str(data.get("version") or ""),
        previous_revision_id=data.get("previous_revision_id"),
        validation_warnings=_warnings_for(entity_id, canon),
    )


class ConstellationService:
    def list_constellations(self, *, galaxy: str | None = None) -> list[ConstellationSummaryModel]:
        canon = CanonLoader().load(_knowledge_root())

        return [
            ConstellationSummaryModel(
                constellation_id=summary.constellation_id,
                slug=summary.slug,
                galaxy=summary.galaxy,
                name=summary.name,
                display_name=summary.display_name,
                status=summary.status,
                version=summary.version,
                camera_anchor_x=summary.camera_anchor_x,
                camera_anchor_y=summary.camera_anchor_y,
            )
            for summary in list_constellation_summaries(canon=canon, galaxy=galaxy)
        ]

    def get_constellation(self, identifier: str) -> ConstellationDetailModel:
        canon = CanonLoader().load(_knowledge_root())
        entity = _find_by_id_or_slug(canon, identifier)

        if entity is None:
            raise ConstellationNotFoundError(
                f"No Constellation found with id or slug '{identifier}'."
            )

        return _detail_for(entity.id, entity.data, canon)

    def approve_constellation(self, constellation_id: str) -> ConstellationDetailModel:
        entity = constellation_workflow.approve_constellation(
            knowledge_root=_knowledge_root(), constellation_id=constellation_id
        )
        graph_service.refresh()
        canon = CanonLoader().load(_knowledge_root())
        return _detail_for(entity.id, entity.data, canon)

    def publish_constellation(self, constellation_id: str) -> ConstellationDetailModel:
        entity = constellation_workflow.publish_constellation(
            knowledge_root=_knowledge_root(), constellation_id=constellation_id
        )
        graph_service.refresh()
        canon = CanonLoader().load(_knowledge_root())
        return _detail_for(entity.id, entity.data, canon)

    def create_revision(self, constellation_id: str) -> ConstellationDetailModel:
        entity = constellation_workflow.create_revision(
            knowledge_root=_knowledge_root(), constellation_id=constellation_id
        )
        graph_service.refresh()
        canon = CanonLoader().load(_knowledge_root())
        return _detail_for(entity.id, entity.data, canon)


constellation_service = ConstellationService()
