"""Backend for `/api/composition-bible` (v1.3.0 -- "Composition Bible
Foundation"). Browse/author `CompositionBible` Canon records and
preview what they resolve to -- explicitly no image generation here,
per the release's own scope note. Every governed field this module
reads or writes is exactly the set `resolve_composition_bible()`
(`numeria_forge.composition.resolver`) and `CompositionBibleValidator`
(`numeria_forge.domain.canon.validation.composition_bible`) already
read, so this service is a thin CRUD/preview layer over those two,
never a second implementation of what "valid" or "resolved" means --
the same boundary `artwork_style_service.py`/
`character_appearance_service.py` draw relative to their own resolver/
validator pairs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.integrity import open_canon_write
from numeria_forge.commands._workspace_shared import next_entity_id, slugify, write_entity
from numeria_forge.composition import (
    CompositionResolutionError,
    ResolvedCompositionBible,
    default_composition_bible_id,
    resolve_composition_bible,
)
from numeria_forge.composition.vocabulary import FULL_VOCABULARY
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.composition_bible import CompositionBibleValidator
from numeria_forge.domain.canon.validation.context import ValidationContext

from app.core.canon_writes import rewrite_record
from app.core import repository_root
from app.models.composition_bible import (
    CompositionBibleDetail,
    CompositionBibleGovernedFields,
    CompositionBibleSummary,
    CompositionBibleUsageItem,
    CompositionVocabulary,
    CreateCompositionBibleRequest,
    ResolvedCompositionBibleModel,
    UpdateCompositionBibleRequest,
)
from app.services import graph_service

COLLECTION = "composition-bibles"


class CompositionBibleNotFoundError(LookupError):
    """No `CompositionBible` exists with the requested id."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _fields_from_data(data: dict[str, Any]) -> CompositionBibleGovernedFields:
    depth_layers = data.get("depth_layers")
    target_use = data.get("target_use")

    return CompositionBibleGovernedFields(
        name=str(data.get("name") or ""),
        is_default=bool(data.get("is_default") or False),
        camera_distance=str(data.get("camera_distance") or ""),
        camera_angle=str(data.get("camera_angle") or ""),
        subject_placement=str(data.get("subject_placement") or ""),
        reading_direction=str(data.get("reading_direction") or ""),
        focus_strategy=str(data.get("focus_strategy") or ""),
        background_complexity=str(data.get("background_complexity") or ""),
        foreground_density=str(data.get("foreground_density") or ""),
        negative_space=str(data.get("negative_space") or ""),
        visual_emphasis=str(data.get("visual_emphasis") or ""),
        page_orientation=str(data.get("page_orientation") or ""),
        text_safe_area=str(data.get("text_safe_area") or ""),
        horizon_position=str(data.get("horizon_position") or ""),
        depth_layers=list(depth_layers) if isinstance(depth_layers, list) else [],
        target_use=list(target_use) if isinstance(target_use, list) else [],
        description=data.get("description"),
    )


def _resolved_to_model(resolved: ResolvedCompositionBible) -> ResolvedCompositionBibleModel:
    return ResolvedCompositionBibleModel(
        composition_bible_id=resolved.composition_bible_id,
        name=resolved.name,
        camera_distance=resolved.camera_distance,
        camera_angle=resolved.camera_angle,
        subject_placement=resolved.subject_placement,
        reading_direction=resolved.reading_direction,
        focus_strategy=resolved.focus_strategy,
        background_complexity=resolved.background_complexity,
        foreground_density=resolved.foreground_density,
        negative_space=resolved.negative_space,
        visual_emphasis=resolved.visual_emphasis,
        page_orientation=resolved.page_orientation,
        text_safe_area=resolved.text_safe_area,
        horizon_position=resolved.horizon_position,
        depth_layers=list(resolved.depth_layers),
        target_use=list(resolved.target_use),
        version=resolved.version,
    )


def _warnings_for(entity_id: str, canon) -> list[str]:  # noqa: ANN001
    result = CompositionBibleValidator().validate(ValidationContext(canon=canon))
    return [
        diagnostic.message
        for diagnostic in result.diagnostics
        if f"'{entity_id}'" in diagnostic.message
    ]


def _usage_for(composition_bible_id: str, canon) -> list[CompositionBibleUsageItem]:  # noqa: ANN001
    """Every real `ArtworkTake` whose own `generation.
    composition_bible_id` provenance names this Composition Bible --
    mirrors `artwork_style_service._usage_for()`/
    `character_appearance_service._usage_for()` exactly, computed
    fresh from the loaded Canon each call."""

    usage: list[CompositionBibleUsageItem] = []

    for take in canon.by_type("ArtworkTake"):
        generation = take.data.get("generation") or {}
        if generation.get("composition_bible_id") != composition_bible_id:
            continue

        usage.append(
            CompositionBibleUsageItem(
                take_id=take.id,
                label=str(take.data.get("name") or take.id),
                approval_status=str(take.data.get("approval_status") or ""),
                published=bool(take.data.get("published")),
            )
        )

    return sorted(usage, key=lambda item: item.take_id)


class CompositionBibleService:
    def list_composition_bibles(self) -> list[CompositionBibleSummary]:
        canon = CanonLoader().load(_knowledge_root())
        default_id = default_composition_bible_id(canon)

        return [
            CompositionBibleSummary(
                id=entity.id,
                name=str(entity.data.get("name") or entity.id),
                status=str(entity.data.get("status") or ""),
                is_default=entity.id == default_id,
            )
            for entity in canon.by_type("CompositionBible")
        ]

    def get_composition_bible(self, composition_bible_id: str) -> CompositionBibleDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(composition_bible_id)

        if entity is None or entity.type != "CompositionBible":
            raise CompositionBibleNotFoundError(
                f"No CompositionBible found with id '{composition_bible_id}'."
            )

        return self._detail_for(entity.id, entity.data, canon)

    def _detail_for(self, entity_id: str, data: dict[str, Any], canon) -> CompositionBibleDetail:  # noqa: ANN001
        resolved: ResolvedCompositionBibleModel | None = None
        resolution_error: str | None = None

        try:
            resolved = _resolved_to_model(
                resolve_composition_bible(entity_id, canon=canon)
            )
        except CompositionResolutionError as exc:
            resolution_error = str(exc)

        default_id = default_composition_bible_id(canon)

        return CompositionBibleDetail(
            id=entity_id,
            status=str(data.get("status") or ""),
            is_default=entity_id == default_id,
            fields=_fields_from_data(data),
            resolved=resolved,
            resolution_error=resolution_error,
            validation_warnings=_warnings_for(entity_id, canon),
            usage=_usage_for(entity_id, canon),
        )

    def create_composition_bible(
        self, request: CreateCompositionBibleRequest
    ) -> CompositionBibleDetail:
        knowledge_root = _knowledge_root()
        with open_canon_write(knowledge_root):
            entity_id = next_entity_id(knowledge_root, "CompositionBible")
            fields = request.fields
            slug = slugify(fields.name)

            entity: dict[str, Any] = {
                "id": entity_id,
                "name": fields.name,
                "type": "CompositionBible",
                "status": "DRAFT",
                "version": "1.0.0",
                "slug": slug,
                "is_default": fields.is_default,
                "camera_distance": fields.camera_distance,
                "camera_angle": fields.camera_angle,
                "subject_placement": fields.subject_placement,
                "reading_direction": fields.reading_direction,
                "focus_strategy": fields.focus_strategy,
                "background_complexity": fields.background_complexity,
                "foreground_density": fields.foreground_density,
                "negative_space": fields.negative_space,
                "visual_emphasis": fields.visual_emphasis,
                "page_orientation": fields.page_orientation,
                "text_safe_area": fields.text_safe_area,
                "horizon_position": fields.horizon_position,
                "depth_layers": list(fields.depth_layers),
                "target_use": list(fields.target_use),
                "description": fields.description,
            }

            write_entity(
                knowledge_root,
                collection=COLLECTION,
                entity_id=entity_id,
                slug=slug,
                yaml_body=_dump(entity),
            )
        graph_service.refresh()

        return self.get_composition_bible(entity_id)

    def update_composition_bible(
        self, composition_bible_id: str, request: UpdateCompositionBibleRequest
    ) -> CompositionBibleDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(composition_bible_id)

        if entity is None or entity.type != "CompositionBible":
            raise CompositionBibleNotFoundError(
                f"No CompositionBible found with id '{composition_bible_id}'."
            )

        data = dict(entity.data)
        fields = request.fields

        data["name"] = fields.name
        data["is_default"] = fields.is_default
        data["camera_distance"] = fields.camera_distance
        data["camera_angle"] = fields.camera_angle
        data["subject_placement"] = fields.subject_placement
        data["reading_direction"] = fields.reading_direction
        data["focus_strategy"] = fields.focus_strategy
        data["background_complexity"] = fields.background_complexity
        data["foreground_density"] = fields.foreground_density
        data["negative_space"] = fields.negative_space
        data["visual_emphasis"] = fields.visual_emphasis
        data["page_orientation"] = fields.page_orientation
        data["text_safe_area"] = fields.text_safe_area
        data["horizon_position"] = fields.horizon_position
        data["depth_layers"] = list(fields.depth_layers)
        data["target_use"] = list(fields.target_use)
        data["description"] = fields.description

        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_composition_bible(composition_bible_id)

    def publish_composition_bible(self, composition_bible_id: str) -> CompositionBibleDetail:
        """Flip `status` to `CANON`, the gate
        `resolve_composition_bible()` itself enforces before a
        Composition Bible can drive real artwork generation (and
        before it's eligible to be the Foundation's active default --
        see `default_composition_bible_id()`)."""

        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(composition_bible_id)

        if entity is None or entity.type != "CompositionBible":
            raise CompositionBibleNotFoundError(
                f"No CompositionBible found with id '{composition_bible_id}'."
            )

        data = dict(entity.data)
        data["status"] = "CANON"
        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_composition_bible(composition_bible_id)

    def get_vocabulary(self) -> CompositionVocabulary:
        """The single authoritative controlled vocabulary -- see
        `CompositionVocabulary`'s own docstring."""

        return CompositionVocabulary(
            fields={field: list(values) for field, values in FULL_VOCABULARY.items()}
        )


composition_bible_service = CompositionBibleService()
