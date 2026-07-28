"""Backend for `/api/character-appearance` (v1.2.0 -- "Character
Appearance Bible"). Browse/author `CharacterAppearance` Canon records
and preview what they resolve to -- mirrors
`app.services.artwork_style_service`'s own shape field-for-field.
Every governed field this module reads or writes is exactly the set
`resolve_character_appearance()`
(`numeria_forge.appearance.resolver`) and
`CharacterAppearanceValidator`
(`numeria_forge.domain.canon.validation.character_appearance`)
already read, so this service is a thin CRUD/preview layer over those
two, never a second implementation of what "valid" or "resolved"
means.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.appearance import (
    AppearanceResolutionError,
    ResolvedAppearance,
    find_appearance_for_character,
    resolve_character_appearance,
)
from numeria_forge.commands._workspace_shared import next_entity_id, slugify, write_entity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.character_appearance import (
    CharacterAppearanceValidator,
)
from numeria_forge.domain.canon.validation.context import ValidationContext

from app.core import repository_root
from app.models.character_appearance import (
    CharacterAppearanceDetail,
    CharacterAppearanceGovernedFields,
    CharacterAppearanceSummary,
    CharacterAppearanceUsageItem,
    CharacterOption,
    CreateCharacterAppearanceRequest,
    ResolvedAppearanceModel,
    UpdateCharacterAppearanceRequest,
)
from app.services import graph_service

COLLECTION = "character-appearances"


class CharacterAppearanceNotFoundError(LookupError):
    """No `CharacterAppearance` exists with the requested id."""


class CharacterNotFoundError(LookupError):
    """No `Character` exists with the requested id."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _character_name(canon, character_id: str) -> str:  # noqa: ANN001
    character = canon.entities.get(character_id)
    if character is None:
        return character_id
    return str(character.data.get("name") or character_id)


def _fields_from_data(data: dict[str, Any]) -> CharacterAppearanceGovernedFields:
    character = data.get("character")
    character_id = (
        str(character.get("id") or "") if isinstance(character, dict) else ""
    )
    expression_range = data.get("expression_range")
    accessories = data.get("accessories")
    forbidden = data.get("forbidden")

    return CharacterAppearanceGovernedFields(
        name=str(data.get("name") or ""),
        character_id=character_id,
        hair=str(data.get("hair") or ""),
        eyes=str(data.get("eyes") or ""),
        face_shape=str(data.get("face_shape") or ""),
        build=str(data.get("build") or ""),
        height=str(data.get("height") or ""),
        skin_tone=str(data.get("skin_tone") or ""),
        smile=str(data.get("smile") or ""),
        expression_range=list(expression_range) if isinstance(expression_range, list) else [],
        accessories=list(accessories) if isinstance(accessories, list) else [],
        forbidden=list(forbidden) if isinstance(forbidden, list) else [],
        description=data.get("description"),
    )


def _resolved_to_model(resolved: ResolvedAppearance) -> ResolvedAppearanceModel:
    return ResolvedAppearanceModel(
        appearance_id=resolved.appearance_id,
        character_id=resolved.character_id,
        name=resolved.name,
        hair=resolved.hair,
        eyes=resolved.eyes,
        face_shape=resolved.face_shape,
        build=resolved.build,
        height=resolved.height,
        skin_tone=resolved.skin_tone,
        smile=resolved.smile,
        expression_range=list(resolved.expression_range),
        accessories=list(resolved.accessories),
        forbidden=list(resolved.forbidden),
        description=resolved.description,
        version=resolved.version,
    )


def _warnings_for(entity_id: str, canon) -> list[str]:  # noqa: ANN001
    result = CharacterAppearanceValidator().validate(ValidationContext(canon=canon))
    return [
        diagnostic.message
        for diagnostic in result.diagnostics
        if f"'{entity_id}'" in diagnostic.message
    ]


def _usage_for(appearance_id: str, canon) -> list[CharacterAppearanceUsageItem]:  # noqa: ANN001
    """Every real `ArtworkTake` whose own `generation.appearance_id`
    provenance names this Appearance Bible -- mirrors
    `artwork_style_service._usage_for()` exactly, computed fresh from
    the loaded Canon each call."""

    usage: list[CharacterAppearanceUsageItem] = []

    for take in canon.by_type("ArtworkTake"):
        generation = take.data.get("generation") or {}
        if generation.get("appearance_id") != appearance_id:
            continue

        usage.append(
            CharacterAppearanceUsageItem(
                take_id=take.id,
                label=str(take.data.get("name") or take.id),
                approval_status=str(take.data.get("approval_status") or ""),
                published=bool(take.data.get("published")),
            )
        )

    return sorted(usage, key=lambda item: item.take_id)


class CharacterAppearanceService:
    def list_characters(self) -> list[CharacterOption]:
        """Every Character in the Foundation, id/name only -- powers
        the Studio's "which Character is this Appearance Bible for"
        picker when creating a new record."""

        canon = CanonLoader().load(_knowledge_root())
        return sorted(
            (
                CharacterOption(id=entity.id, name=str(entity.data.get("name") or entity.id))
                for entity in canon.by_type("Character")
            ),
            key=lambda option: option.name,
        )

    def list_character_appearances(self) -> list[CharacterAppearanceSummary]:
        canon = CanonLoader().load(_knowledge_root())

        summaries: list[CharacterAppearanceSummary] = []
        for entity in canon.by_type("CharacterAppearance"):
            character = entity.data.get("character")
            character_id = (
                str(character.get("id") or "") if isinstance(character, dict) else ""
            )
            default_id = (
                find_appearance_for_character(character_id, canon=canon)
                if character_id
                else None
            )
            summaries.append(
                CharacterAppearanceSummary(
                    id=entity.id,
                    name=str(entity.data.get("name") or entity.id),
                    status=str(entity.data.get("status") or ""),
                    character_id=character_id,
                    character_name=_character_name(canon, character_id),
                    is_default=entity.id == default_id,
                )
            )
        return summaries

    def get_character_appearance(self, appearance_id: str) -> CharacterAppearanceDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(appearance_id)

        if entity is None or entity.type != "CharacterAppearance":
            raise CharacterAppearanceNotFoundError(
                f"No CharacterAppearance found with id '{appearance_id}'."
            )

        return self._detail_for(entity.id, entity.data, canon)

    def _detail_for(self, entity_id: str, data: dict[str, Any], canon) -> CharacterAppearanceDetail:  # noqa: ANN001
        resolved: ResolvedAppearanceModel | None = None
        resolution_error: str | None = None

        try:
            resolved = _resolved_to_model(
                resolve_character_appearance(entity_id, canon=canon)
            )
        except AppearanceResolutionError as exc:
            resolution_error = str(exc)

        character = data.get("character")
        character_id = (
            str(character.get("id") or "") if isinstance(character, dict) else ""
        )
        default_id = (
            find_appearance_for_character(character_id, canon=canon)
            if character_id
            else None
        )

        return CharacterAppearanceDetail(
            id=entity_id,
            status=str(data.get("status") or ""),
            is_default=entity_id == default_id,
            fields=_fields_from_data(data),
            resolved=resolved,
            resolution_error=resolution_error,
            validation_warnings=_warnings_for(entity_id, canon),
            usage=_usage_for(entity_id, canon),
        )

    def create_character_appearance(
        self, request: CreateCharacterAppearanceRequest
    ) -> CharacterAppearanceDetail:
        knowledge_root = _knowledge_root()
        canon = CanonLoader().load(knowledge_root)
        fields = request.fields

        character = canon.entities.get(fields.character_id)
        if character is None or character.type != "Character":
            raise CharacterNotFoundError(
                f"No Character found with id '{fields.character_id}'."
            )

        entity_id = next_entity_id(knowledge_root, "CharacterAppearance")
        slug = slugify(fields.name)

        entity: dict[str, Any] = {
            "id": entity_id,
            "name": fields.name,
            "type": "CharacterAppearance",
            "status": "DRAFT",
            "version": "1.0.0",
            "slug": slug,
            "character": {"id": fields.character_id},
            "hair": fields.hair,
            "eyes": fields.eyes,
            "face_shape": fields.face_shape,
            "build": fields.build,
            "height": fields.height,
            "skin_tone": fields.skin_tone,
            "smile": fields.smile,
            "expression_range": list(fields.expression_range),
            "accessories": list(fields.accessories),
            "forbidden": list(fields.forbidden),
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

        return self.get_character_appearance(entity_id)

    def update_character_appearance(
        self, appearance_id: str, request: UpdateCharacterAppearanceRequest
    ) -> CharacterAppearanceDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(appearance_id)

        if entity is None or entity.type != "CharacterAppearance":
            raise CharacterAppearanceNotFoundError(
                f"No CharacterAppearance found with id '{appearance_id}'."
            )

        data = dict(entity.data)
        fields = request.fields

        data["name"] = fields.name
        if fields.character_id:
            data["character"] = {"id": fields.character_id}
        data["hair"] = fields.hair
        data["eyes"] = fields.eyes
        data["face_shape"] = fields.face_shape
        data["build"] = fields.build
        data["height"] = fields.height
        data["skin_tone"] = fields.skin_tone
        data["smile"] = fields.smile
        data["expression_range"] = list(fields.expression_range)
        data["accessories"] = list(fields.accessories)
        data["forbidden"] = list(fields.forbidden)
        data["description"] = fields.description

        entity.source_path.write_text(_dump(data), encoding="utf-8")
        graph_service.refresh()

        return self.get_character_appearance(appearance_id)

    def publish_character_appearance(self, appearance_id: str) -> CharacterAppearanceDetail:
        """Flip `status` to `CANON`, the gate
        `resolve_character_appearance()` itself enforces before an
        Appearance Bible can drive real portrait generation."""

        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(appearance_id)

        if entity is None or entity.type != "CharacterAppearance":
            raise CharacterAppearanceNotFoundError(
                f"No CharacterAppearance found with id '{appearance_id}'."
            )

        data = dict(entity.data)
        data["status"] = "CANON"
        entity.source_path.write_text(_dump(data), encoding="utf-8")
        graph_service.refresh()

        return self.get_character_appearance(appearance_id)


character_appearance_service = CharacterAppearanceService()
