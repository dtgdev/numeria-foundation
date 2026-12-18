"""Backend for `/api/character-reference-set` (v1.5.0 -- "Character
Reference Set Foundation"). Browse/author `CharacterReferenceSet`
Canon records and preview what they resolve to -- mirrors
`app.services.character_appearance_service`'s own shape field-for-
field. Every governed field this module reads or writes is exactly
the set `resolve_character_reference_set()`
(`numeria_forge.reference.resolver`) and `CharacterReferenceSetValidator`
(`numeria_forge.domain.canon.validation.character_reference_set`)
already read, so this service is a thin CRUD/preview layer over those
two, never a second implementation of what "valid" or "resolved"
means.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.integrity import open_canon_write
from numeria_forge.commands._workspace_shared import next_entity_id, slugify, write_entity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.character_reference_set import (
    CharacterReferenceSetValidator,
)
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.reference import (
    REFERENCE_ROLES,
    ReferenceResolutionError,
    ResolvedCharacterReferenceSet,
    find_active_reference_set_for_character,
    resolve_character_reference_set,
)

from app.core.canon_writes import rewrite_record
from app.core import repository_root
from app.models.character_reference_set import (
    CharacterOption,
    CharacterReferenceSetDetail,
    CharacterReferenceSetGovernedFields,
    CharacterReferenceSetSummary,
    CharacterReferenceSetUsageItem,
    CreateCharacterReferenceSetRequest,
    PublishedTakeOption,
    ReferenceEntry,
    ResolvedReferenceAssetModel,
    ResolvedReferenceSetModel,
    UpdateCharacterReferenceSetRequest,
)
from app.services import graph_service

COLLECTION = "character-reference-sets"


class CharacterReferenceSetNotFoundError(LookupError):
    """No `CharacterReferenceSet` exists with the requested id."""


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


def _artwork_character_id(canon, artwork_id: str) -> str:  # noqa: ANN001
    """An `ArtworkTake` names its `Artwork` slot, not a Character
    directly -- an `Artwork` record is the one that carries
    `character.id`. Mirrors how `artwork_authoring_service` itself
    resolves a take back to its owning Character."""

    artwork = canon.entities.get(artwork_id)
    if artwork is None:
        return ""
    character = artwork.data.get("character")
    return str(character.get("id") or "") if isinstance(character, dict) else ""


def _fields_from_data(data: dict[str, Any]) -> CharacterReferenceSetGovernedFields:
    character = data.get("character")
    character_id = (
        str(character.get("id") or "") if isinstance(character, dict) else ""
    )
    references_raw = data.get("references")
    references: list[ReferenceEntry] = []
    if isinstance(references_raw, list):
        for entry in references_raw:
            if isinstance(entry, dict):
                references.append(
                    ReferenceEntry(
                        role=str(entry.get("role") or ""),
                        artwork_take_id=str(entry.get("artwork_take_id") or ""),
                    )
                )

    return CharacterReferenceSetGovernedFields(
        name=str(data.get("name") or ""),
        character_id=character_id,
        is_active=bool(data.get("is_active") or False),
        references=references,
    )


def _enrich_references(
    fields: CharacterReferenceSetGovernedFields, canon
) -> CharacterReferenceSetGovernedFields:  # noqa: ANN001
    """Fill in `checksum`/`take_label`/`published` on every reference
    entry, read fresh from the `ArtworkTake` it points at -- read-only
    enrichment for display, never written back to the on-disk record."""

    enriched: list[ReferenceEntry] = []
    for entry in fields.references:
        take = canon.entities.get(entry.artwork_take_id)
        checksum = ""
        label = entry.artwork_take_id
        published = False
        if take is not None and take.type == "ArtworkTake":
            label = str(take.data.get("name") or take.id)
            published = bool(take.data.get("published"))
            image = take.data.get("image") or {}
            checksum = str(image.get("checksum") or "")
        enriched.append(
            ReferenceEntry(
                role=entry.role,
                artwork_take_id=entry.artwork_take_id,
                checksum=checksum,
                take_label=label,
                published=published,
            )
        )
    return CharacterReferenceSetGovernedFields(
        name=fields.name,
        character_id=fields.character_id,
        is_active=fields.is_active,
        references=enriched,
    )


def _resolved_to_model(resolved: ResolvedCharacterReferenceSet) -> ResolvedReferenceSetModel:
    return ResolvedReferenceSetModel(
        reference_set_id=resolved.reference_set_id,
        character_id=resolved.character_id,
        name=resolved.name,
        references=[
            ResolvedReferenceAssetModel(
                role=reference.role,
                artwork_take_id=reference.artwork_take_id,
                checksum=reference.checksum,
                image_path=reference.image_path,
            )
            for reference in resolved.references
        ],
        version=resolved.version,
    )


def _warnings_for(entity_id: str, canon) -> list[str]:  # noqa: ANN001
    result = CharacterReferenceSetValidator().validate(ValidationContext(canon=canon))
    return [
        diagnostic.message
        for diagnostic in result.diagnostics
        if f"'{entity_id}'" in diagnostic.message
    ]


def _usage_for(reference_set_id: str, canon) -> list[CharacterReferenceSetUsageItem]:  # noqa: ANN001
    """Every real `ArtworkTake` whose own `generation.reference_set_id`
    provenance names this Reference Set -- mirrors
    `character_appearance_service._usage_for()` exactly, computed
    fresh from the loaded Canon each call."""

    usage: list[CharacterReferenceSetUsageItem] = []

    for take in canon.by_type("ArtworkTake"):
        generation = take.data.get("generation") or {}
        if generation.get("reference_set_id") != reference_set_id:
            continue

        usage.append(
            CharacterReferenceSetUsageItem(
                take_id=take.id,
                label=str(take.data.get("name") or take.id),
                approval_status=str(take.data.get("approval_status") or ""),
                published=bool(take.data.get("published")),
            )
        )

    return sorted(usage, key=lambda item: item.take_id)


class CharacterReferenceSetService:
    def list_characters(self) -> list[CharacterOption]:
        """Every Character in the Foundation, id/name only -- powers
        the Studio's "which Character is this Reference Set for"
        picker when creating a new record."""

        canon = CanonLoader().load(_knowledge_root())
        return sorted(
            (
                CharacterOption(id=entity.id, name=str(entity.data.get("name") or entity.id))
                for entity in canon.by_type("Character")
            ),
            key=lambda option: option.name,
        )

    def list_roles(self) -> list[str]:
        """This Foundation's own governed reference roles, in display
        order -- powers the Studio's role picker. Single source of
        truth: `numeria_forge.reference.vocabulary.REFERENCE_ROLES`,
        never hand-duplicated here."""

        return list(REFERENCE_ROLES)

    def list_published_takes(self, character_id: str | None = None) -> list[PublishedTakeOption]:
        """Every published `ArtworkTake` in the Foundation (optionally
        filtered to one Character) -- the Canon-legal candidate pool a
        Studio reference picker offers. Never includes an unpublished
        take: the same "references must point only to published
        Artwork Takes" Canon Rule `resolve_character_reference_set()`
        itself enforces, surfaced here before authoring, not just at
        resolution time."""

        canon = CanonLoader().load(_knowledge_root())
        options: list[PublishedTakeOption] = []

        for take in canon.by_type("ArtworkTake"):
            if not take.data.get("published"):
                continue

            artwork = take.data.get("artwork")
            artwork_id = (
                str(artwork.get("id") or "") if isinstance(artwork, dict) else ""
            )
            take_character_id = _artwork_character_id(canon, artwork_id)

            if character_id and take_character_id != character_id:
                continue

            image = take.data.get("image") or {}
            checksum = str(image.get("checksum") or "")

            options.append(
                PublishedTakeOption(
                    take_id=take.id,
                    label=str(take.data.get("name") or take.id),
                    artwork_id=artwork_id,
                    character_id=take_character_id,
                    checksum=checksum,
                    has_checksum=bool(checksum),
                )
            )

        return sorted(options, key=lambda option: option.take_id)

    def list_character_reference_sets(self) -> list[CharacterReferenceSetSummary]:
        canon = CanonLoader().load(_knowledge_root())

        summaries: list[CharacterReferenceSetSummary] = []
        for entity in canon.by_type("CharacterReferenceSet"):
            character = entity.data.get("character")
            character_id = (
                str(character.get("id") or "") if isinstance(character, dict) else ""
            )
            active_id = (
                find_active_reference_set_for_character(character_id, canon=canon)
                if character_id
                else None
            )
            summaries.append(
                CharacterReferenceSetSummary(
                    id=entity.id,
                    name=str(entity.data.get("name") or entity.id),
                    status=str(entity.data.get("status") or ""),
                    character_id=character_id,
                    character_name=_character_name(canon, character_id),
                    is_active=bool(entity.data.get("is_active") or False),
                    is_effective_active=entity.id == active_id,
                )
            )
        return summaries

    def get_character_reference_set(self, reference_set_id: str) -> CharacterReferenceSetDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(reference_set_id)

        if entity is None or entity.type != "CharacterReferenceSet":
            raise CharacterReferenceSetNotFoundError(
                f"No CharacterReferenceSet found with id '{reference_set_id}'."
            )

        return self._detail_for(entity.id, entity.data, canon)

    def _detail_for(self, entity_id: str, data: dict[str, Any], canon) -> CharacterReferenceSetDetail:  # noqa: ANN001
        resolved: ResolvedReferenceSetModel | None = None
        resolution_error: str | None = None

        try:
            resolved = _resolved_to_model(
                resolve_character_reference_set(entity_id, canon=canon)
            )
        except ReferenceResolutionError as exc:
            resolution_error = str(exc)

        character = data.get("character")
        character_id = (
            str(character.get("id") or "") if isinstance(character, dict) else ""
        )
        active_id = (
            find_active_reference_set_for_character(character_id, canon=canon)
            if character_id
            else None
        )

        return CharacterReferenceSetDetail(
            id=entity_id,
            status=str(data.get("status") or ""),
            is_active=bool(data.get("is_active") or False),
            is_effective_active=entity_id == active_id,
            fields=_enrich_references(_fields_from_data(data), canon),
            resolved=resolved,
            resolution_error=resolution_error,
            validation_warnings=_warnings_for(entity_id, canon),
            usage=_usage_for(entity_id, canon),
        )

    def create_character_reference_set(
        self, request: CreateCharacterReferenceSetRequest
    ) -> CharacterReferenceSetDetail:
        knowledge_root = _knowledge_root()
        canon = CanonLoader().load(knowledge_root)
        fields = request.fields

        character = canon.entities.get(fields.character_id)
        if character is None or character.type != "Character":
            raise CharacterNotFoundError(
                f"No Character found with id '{fields.character_id}'."
            )

        with open_canon_write(knowledge_root):
            entity_id = next_entity_id(knowledge_root, "CharacterReferenceSet")
            slug = slugify(fields.name)

            entity: dict[str, Any] = {
                "id": entity_id,
                "name": fields.name,
                "type": "CharacterReferenceSet",
                "status": "DRAFT",
                "version": "1.0.0",
                "slug": slug,
                "character": {"id": fields.character_id},
                "is_active": fields.is_active,
                "references": [
                    {"role": reference.role, "artwork_take_id": reference.artwork_take_id}
                    for reference in fields.references
                ],
            }

            write_entity(
                knowledge_root,
                collection=COLLECTION,
                entity_id=entity_id,
                slug=slug,
                yaml_body=_dump(entity),
            )
        graph_service.refresh()

        return self.get_character_reference_set(entity_id)

    def update_character_reference_set(
        self, reference_set_id: str, request: UpdateCharacterReferenceSetRequest
    ) -> CharacterReferenceSetDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(reference_set_id)

        if entity is None or entity.type != "CharacterReferenceSet":
            raise CharacterReferenceSetNotFoundError(
                f"No CharacterReferenceSet found with id '{reference_set_id}'."
            )

        data = dict(entity.data)
        fields = request.fields

        data["name"] = fields.name
        if fields.character_id:
            data["character"] = {"id": fields.character_id}
        data["is_active"] = fields.is_active
        data["references"] = [
            {"role": reference.role, "artwork_take_id": reference.artwork_take_id}
            for reference in fields.references
        ]

        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_character_reference_set(reference_set_id)

    def publish_character_reference_set(
        self, reference_set_id: str
    ) -> CharacterReferenceSetDetail:
        """Flip `status` to `CANON`, the gate
        `resolve_character_reference_set()` itself enforces before a
        Reference Set can govern real reference-guided generation."""

        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(reference_set_id)

        if entity is None or entity.type != "CharacterReferenceSet":
            raise CharacterReferenceSetNotFoundError(
                f"No CharacterReferenceSet found with id '{reference_set_id}'."
            )

        data = dict(entity.data)
        data["status"] = "CANON"
        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_character_reference_set(reference_set_id)


character_reference_set_service = CharacterReferenceSetService()
