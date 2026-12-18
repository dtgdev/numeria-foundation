"""Backend for `/api/artwork-style` (v1.1.0 -- "Artwork Style Bible
Foundation"). Browse/author `StyleBible` Canon records and preview
what they resolve to -- explicitly no image generation here, per the
release's own scope note. Every governed field this module reads or
writes is exactly the set `resolve_style_bible()`
(`numeria_forge.style.resolver`) and `StyleBibleValidator`
(`numeria_forge.domain.canon.validation.style_bible`) already read,
so this service is a thin CRUD/preview layer over those two, never a
second implementation of what "valid" or "resolved" means -- the same
boundary `artwork_authoring_service.py` draws relative to
`numeria_forge.artwork.pipeline`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.integrity import open_canon_write
from numeria_forge.commands._workspace_shared import next_entity_id, slugify, write_entity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.style_bible import StyleBibleValidator
from numeria_forge.style import ResolvedStyle, StyleBibleResolutionError, default_style_bible_id, resolve_style_bible

from app.core.canon_writes import rewrite_record
from app.core import repository_root
from app.models.artwork_style import (
    ColorPaletteModel,
    CreateStyleBibleRequest,
    ResolvedStyleModel,
    StyleBibleDetail,
    StyleBibleGovernedFields,
    StyleBibleSummary,
    StyleBibleUsageItem,
    TargetAgeModel,
    UpdateStyleBibleRequest,
)
from app.services import graph_service

COLLECTION = "style-bibles"


class StyleBibleNotFoundError(LookupError):
    """No `StyleBible` exists with the requested id."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _fields_from_data(data: dict[str, Any]) -> StyleBibleGovernedFields:
    palette = data.get("color_palette")
    primary = palette.get("primary") if isinstance(palette, dict) else None
    target_age = data.get("target_age")

    return StyleBibleGovernedFields(
        name=str(data.get("name") or ""),
        style_family=str(data.get("style_family") or ""),
        color_palette=ColorPaletteModel(
            primary=list(primary) if isinstance(primary, list) else []
        ),
        line_style=str(data.get("line_style") or ""),
        lighting=str(data.get("lighting") or ""),
        rendering=str(data.get("rendering") or ""),
        camera=str(data.get("camera") or ""),
        humor=data.get("humor"),
        target_age=(
            TargetAgeModel(min=target_age.get("min"), max=target_age.get("max"))
            if isinstance(target_age, dict)
            else None
        ),
        description=data.get("description"),
    )


def _resolved_to_model(resolved: ResolvedStyle) -> ResolvedStyleModel:
    return ResolvedStyleModel(
        style_bible_id=resolved.style_bible_id,
        name=resolved.name,
        style_family=resolved.style_family,
        color_palette_primary=list(resolved.color_palette_primary),
        line_style=resolved.line_style,
        lighting=resolved.lighting,
        rendering=resolved.rendering,
        camera=resolved.camera,
        humor=resolved.humor,
        target_age_min=resolved.target_age_min,
        target_age_max=resolved.target_age_max,
        version=resolved.version,
    )


def _warnings_for(entity_id: str, canon) -> list[str]:  # noqa: ANN001
    result = StyleBibleValidator().validate(ValidationContext(canon=canon))
    return [
        diagnostic.message
        for diagnostic in result.diagnostics
        if f"'{entity_id}'" in diagnostic.message
    ]


def _usage_for(style_bible_id: str, canon) -> list[StyleBibleUsageItem]:  # noqa: ANN001
    """Bible-unification pass: every real `ArtworkTake` whose own
    `generation.style_bible_id` provenance names this Style Bible --
    computed fresh from the loaded Canon each call, never cached,
    since a take's `generation:` block is only ever written once at
    generation time and this is simply reading it back."""

    usage: list[StyleBibleUsageItem] = []

    for take in canon.by_type("ArtworkTake"):
        generation = take.data.get("generation") or {}
        if generation.get("style_bible_id") != style_bible_id:
            continue

        usage.append(
            StyleBibleUsageItem(
                take_id=take.id,
                label=str(take.data.get("name") or take.id),
                approval_status=str(take.data.get("approval_status") or ""),
                published=bool(take.data.get("published")),
            )
        )

    return sorted(usage, key=lambda item: item.take_id)


class ArtworkStyleService:
    def list_style_bibles(self) -> list[StyleBibleSummary]:
        canon = CanonLoader().load(_knowledge_root())
        default_id = default_style_bible_id(canon)

        return [
            StyleBibleSummary(
                id=entity.id,
                name=str(entity.data.get("name") or entity.id),
                status=str(entity.data.get("status") or ""),
                style_family=entity.data.get("style_family"),
                is_default=entity.id == default_id,
            )
            for entity in canon.by_type("StyleBible")
        ]

    def get_style_bible(self, style_bible_id: str) -> StyleBibleDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(style_bible_id)

        if entity is None or entity.type != "StyleBible":
            raise StyleBibleNotFoundError(
                f"No StyleBible found with id '{style_bible_id}'."
            )

        return self._detail_for(entity.id, entity.data, canon)

    def _detail_for(self, entity_id: str, data: dict[str, Any], canon) -> StyleBibleDetail:  # noqa: ANN001
        resolved: ResolvedStyleModel | None = None
        resolution_error: str | None = None

        try:
            resolved = _resolved_to_model(resolve_style_bible(entity_id, canon=canon))
        except StyleBibleResolutionError as exc:
            resolution_error = str(exc)

        default_id = default_style_bible_id(canon)

        return StyleBibleDetail(
            id=entity_id,
            status=str(data.get("status") or ""),
            is_default=entity_id == default_id,
            fields=_fields_from_data(data),
            resolved=resolved,
            resolution_error=resolution_error,
            validation_warnings=_warnings_for(entity_id, canon),
            usage=_usage_for(entity_id, canon),
        )

    def create_style_bible(self, request: CreateStyleBibleRequest) -> StyleBibleDetail:
        knowledge_root = _knowledge_root()
        with open_canon_write(knowledge_root):
            entity_id = next_entity_id(knowledge_root, "StyleBible")
            fields = request.fields
            slug = slugify(fields.name)

            entity: dict[str, Any] = {
                "id": entity_id,
                "name": fields.name,
                "type": "StyleBible",
                "status": "DRAFT",
                "version": "1.0.0",
                "slug": slug,
                "style_family": fields.style_family,
                "color_palette": {"primary": list(fields.color_palette.primary)},
                "line_style": fields.line_style,
                "lighting": fields.lighting,
                "rendering": fields.rendering,
                "camera": fields.camera,
                "humor": fields.humor,
                "target_age": (
                    {"min": fields.target_age.min, "max": fields.target_age.max}
                    if fields.target_age is not None
                    else None
                ),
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

        return self.get_style_bible(entity_id)

    def update_style_bible(
        self, style_bible_id: str, request: UpdateStyleBibleRequest
    ) -> StyleBibleDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(style_bible_id)

        if entity is None or entity.type != "StyleBible":
            raise StyleBibleNotFoundError(
                f"No StyleBible found with id '{style_bible_id}'."
            )

        data = dict(entity.data)
        fields = request.fields

        data["name"] = fields.name
        data["style_family"] = fields.style_family
        data["color_palette"] = {"primary": list(fields.color_palette.primary)}
        data["line_style"] = fields.line_style
        data["lighting"] = fields.lighting
        data["rendering"] = fields.rendering
        data["camera"] = fields.camera
        data["humor"] = fields.humor
        data["target_age"] = (
            {"min": fields.target_age.min, "max": fields.target_age.max}
            if fields.target_age is not None
            else None
        )
        data["description"] = fields.description

        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_style_bible(style_bible_id)

    def publish_style_bible(self, style_bible_id: str) -> StyleBibleDetail:
        """Flip `status` to `CANON`, the gate `resolve_style_bible()`
        itself enforces before a Style Bible can drive real artwork
        generation."""

        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(style_bible_id)

        if entity is None or entity.type != "StyleBible":
            raise StyleBibleNotFoundError(
                f"No StyleBible found with id '{style_bible_id}'."
            )

        data = dict(entity.data)
        data["status"] = "CANON"
        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_style_bible(style_bible_id)


artwork_style_service = ArtworkStyleService()
