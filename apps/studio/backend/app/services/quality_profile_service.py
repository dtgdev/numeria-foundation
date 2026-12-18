"""Backend for `/api/quality-profile` (v1.4.0 -- "Artwork Quality Gate
Foundation"). Browse/author `ArtworkQualityProfile` Canon records and
preview what they resolve to. Every governed field this module reads
or writes is exactly the set `resolve_artwork_quality_profile()`
(`numeria_forge.quality.resolver`) and `ArtworkQualityProfileValidator`
(`numeria_forge.domain.canon.validation.artwork_quality_profile`)
already read, so this service is a thin CRUD/preview layer over those
two, never a second implementation of what "valid" or "resolved"
means -- the same boundary `composition_bible_service.py` draws
relative to its own resolver/validator pair.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.integrity import open_canon_write
from numeria_forge.artwork.validation import SUPPORTED_FORMATS
from numeria_forge.commands._workspace_shared import next_entity_id, slugify, write_entity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.artwork_quality_profile import (
    ArtworkQualityProfileValidator,
)
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.quality import (
    QualityProfileResolutionError,
    ResolvedArtworkQualityProfile,
    default_artwork_quality_profile_id,
    resolve_artwork_quality_profile,
)

from app.core.canon_writes import rewrite_record
from app.core import repository_root
from app.models.quality_profile import (
    CreateQualityProfileRequest,
    QualityFormatsResponse,
    QualityProfileDetail,
    QualityProfileGovernedFields,
    QualityProfileSummary,
    QualityProfileUsageItem,
    ResolvedArtworkQualityProfileModel,
    UpdateQualityProfileRequest,
)
from app.services import graph_service

COLLECTION = "artwork-quality-profiles"


class QualityProfileNotFoundError(LookupError):
    """No `ArtworkQualityProfile` exists with the requested id."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _fields_from_data(data: dict[str, Any]) -> QualityProfileGovernedFields:
    allowed_formats = data.get("allowed_formats")

    return QualityProfileGovernedFields(
        name=str(data.get("name") or ""),
        is_default=bool(data.get("is_default") or False),
        minimum_width=int(data.get("minimum_width") or 0),
        minimum_height=int(data.get("minimum_height") or 0),
        allowed_formats=list(allowed_formats) if isinstance(allowed_formats, list) else [],
        require_style_bible=bool(data.get("require_style_bible", True)),
        require_appearance_bible=bool(data.get("require_appearance_bible", True)),
        require_composition_bible=bool(data.get("require_composition_bible", True)),
        require_prompt_checksum=bool(data.get("require_prompt_checksum", True)),
        require_output_checksum=bool(data.get("require_output_checksum", True)),
    )


def _resolved_to_model(
    resolved: ResolvedArtworkQualityProfile,
) -> ResolvedArtworkQualityProfileModel:
    return ResolvedArtworkQualityProfileModel(
        quality_profile_id=resolved.quality_profile_id,
        name=resolved.name,
        minimum_width=resolved.minimum_width,
        minimum_height=resolved.minimum_height,
        allowed_formats=list(resolved.allowed_formats),
        require_style_bible=resolved.require_style_bible,
        require_appearance_bible=resolved.require_appearance_bible,
        require_composition_bible=resolved.require_composition_bible,
        require_prompt_checksum=resolved.require_prompt_checksum,
        require_output_checksum=resolved.require_output_checksum,
        version=resolved.version,
    )


def _warnings_for(entity_id: str, canon) -> list[str]:  # noqa: ANN001
    result = ArtworkQualityProfileValidator().validate(ValidationContext(canon=canon))
    return [
        diagnostic.message
        for diagnostic in result.diagnostics
        if f"'{entity_id}'" in diagnostic.message
    ]


def _usage_for(quality_profile_id: str, canon) -> list[QualityProfileUsageItem]:  # noqa: ANN001
    """Every real `ArtworkTake` whose own `quality.
    quality_profile_id` provenance names this Quality Profile --
    mirrors `composition_bible_service._usage_for()`, computed fresh
    from the loaded Canon each call."""

    usage: list[QualityProfileUsageItem] = []

    for take in canon.by_type("ArtworkTake"):
        quality_block = take.data.get("quality") or {}
        if quality_block.get("quality_profile_id") != quality_profile_id:
            continue

        usage.append(
            QualityProfileUsageItem(
                take_id=take.id,
                label=str(take.data.get("name") or take.id),
                status=str(quality_block.get("status") or ""),
                evaluated_at=quality_block.get("evaluated_at"),
            )
        )

    return sorted(usage, key=lambda item: item.take_id)


class QualityProfileService:
    def list_quality_profiles(self) -> list[QualityProfileSummary]:
        canon = CanonLoader().load(_knowledge_root())
        default_id = default_artwork_quality_profile_id(canon)

        return [
            QualityProfileSummary(
                id=entity.id,
                name=str(entity.data.get("name") or entity.id),
                status=str(entity.data.get("status") or ""),
                is_default=entity.id == default_id,
            )
            for entity in canon.by_type("ArtworkQualityProfile")
        ]

    def get_quality_profile(self, quality_profile_id: str) -> QualityProfileDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(quality_profile_id)

        if entity is None or entity.type != "ArtworkQualityProfile":
            raise QualityProfileNotFoundError(
                f"No ArtworkQualityProfile found with id '{quality_profile_id}'."
            )

        return self._detail_for(entity.id, entity.data, canon)

    def _detail_for(self, entity_id: str, data: dict[str, Any], canon) -> QualityProfileDetail:  # noqa: ANN001
        resolved: ResolvedArtworkQualityProfileModel | None = None
        resolution_error: str | None = None

        try:
            resolved = _resolved_to_model(
                resolve_artwork_quality_profile(entity_id, canon=canon)
            )
        except QualityProfileResolutionError as exc:
            resolution_error = str(exc)

        default_id = default_artwork_quality_profile_id(canon)

        return QualityProfileDetail(
            id=entity_id,
            status=str(data.get("status") or ""),
            is_default=entity_id == default_id,
            fields=_fields_from_data(data),
            resolved=resolved,
            resolution_error=resolution_error,
            validation_warnings=_warnings_for(entity_id, canon),
            usage=_usage_for(entity_id, canon),
        )

    def create_quality_profile(
        self, request: CreateQualityProfileRequest
    ) -> QualityProfileDetail:
        knowledge_root = _knowledge_root()
        with open_canon_write(knowledge_root):
            entity_id = next_entity_id(knowledge_root, "ArtworkQualityProfile")
            fields = request.fields
            slug = slugify(fields.name)

            entity: dict[str, Any] = {
                "id": entity_id,
                "name": fields.name,
                "type": "ArtworkQualityProfile",
                "status": "DRAFT",
                "version": "1.0.0",
                "slug": slug,
                "is_default": fields.is_default,
                "minimum_width": fields.minimum_width,
                "minimum_height": fields.minimum_height,
                "allowed_formats": list(fields.allowed_formats),
                "require_style_bible": fields.require_style_bible,
                "require_appearance_bible": fields.require_appearance_bible,
                "require_composition_bible": fields.require_composition_bible,
                "require_prompt_checksum": fields.require_prompt_checksum,
                "require_output_checksum": fields.require_output_checksum,
            }

            write_entity(
                knowledge_root,
                collection=COLLECTION,
                entity_id=entity_id,
                slug=slug,
                yaml_body=_dump(entity),
            )
        graph_service.refresh()

        return self.get_quality_profile(entity_id)

    def update_quality_profile(
        self, quality_profile_id: str, request: UpdateQualityProfileRequest
    ) -> QualityProfileDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(quality_profile_id)

        if entity is None or entity.type != "ArtworkQualityProfile":
            raise QualityProfileNotFoundError(
                f"No ArtworkQualityProfile found with id '{quality_profile_id}'."
            )

        data = dict(entity.data)
        fields = request.fields

        data["name"] = fields.name
        data["is_default"] = fields.is_default
        data["minimum_width"] = fields.minimum_width
        data["minimum_height"] = fields.minimum_height
        data["allowed_formats"] = list(fields.allowed_formats)
        data["require_style_bible"] = fields.require_style_bible
        data["require_appearance_bible"] = fields.require_appearance_bible
        data["require_composition_bible"] = fields.require_composition_bible
        data["require_prompt_checksum"] = fields.require_prompt_checksum
        data["require_output_checksum"] = fields.require_output_checksum

        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_quality_profile(quality_profile_id)

    def publish_quality_profile(self, quality_profile_id: str) -> QualityProfileDetail:
        """Flip `status` to `CANON`, the gate
        `resolve_artwork_quality_profile()` itself enforces before a
        Quality Profile can gate real artwork generation (and before
        it's eligible to be the Foundation's active default -- see
        `default_artwork_quality_profile_id()`)."""

        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(quality_profile_id)

        if entity is None or entity.type != "ArtworkQualityProfile":
            raise QualityProfileNotFoundError(
                f"No ArtworkQualityProfile found with id '{quality_profile_id}'."
            )

        data = dict(entity.data)
        data["status"] = "CANON"
        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_quality_profile(quality_profile_id)

    def get_formats(self) -> QualityFormatsResponse:
        """The single authoritative list of output formats
        generation-time validation actually supports."""

        return QualityFormatsResponse(formats=list(SUPPORTED_FORMATS))


quality_profile_service = QualityProfileService()
