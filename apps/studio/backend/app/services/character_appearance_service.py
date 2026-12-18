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

from numeria_forge.integrity import open_canon_write
from numeria_forge.appearance import (
    AppearanceResolutionError,
    AppearanceWorkflowError,
    ResolvedAppearance,
    approve_appearance,
    create_revision,
    existing_default_conflict,
    find_appearance_for_character,
    resolve_character_appearance,
    revision_history,
    validate_for_approval,
)
from numeria_forge.appearance.vocabulary import (
    DIVERSITY_ATTRIBUTE_VOCABULARY,
    SUPPORTED_SKIN_TONE_CATEGORIES,
)
from numeria_forge.commands._workspace_shared import next_entity_id, slugify, write_entity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation.character_appearance import (
    CharacterAppearanceValidator,
)
from numeria_forge.domain.canon.validation.context import ValidationContext

from app.core.canon_writes import rewrite_record
from app.core import repository_root
from app.models.character_appearance import (
    ApprovalDiagnosticModel,
    ApprovalModel,
    CharacterAppearanceDetail,
    CharacterAppearanceGovernedFields,
    CharacterAppearanceRevisionSummary,
    CharacterAppearanceSummary,
    CharacterAppearanceUsageItem,
    CharacterAppearanceVocabulary,
    CharacterOption,
    CreateCharacterAppearanceRequest,
    DiversityAttributesFields,
    ExistingDefaultModel,
    IdentityLockModel,
    ResolvedAppearanceModel,
    ResolvedDiversityAttributesModel,
    UpdateCharacterAppearanceRequest,
)
from app.services import graph_service

COLLECTION = "character-appearances"


class CharacterAppearanceNotFoundError(LookupError):
    """No `CharacterAppearance` exists with the requested id."""


class CharacterNotFoundError(LookupError):
    """No `Character` exists with the requested id."""


class CharacterAppearanceCanonImmutableError(ValueError):
    """v1.8.0 -- "Character Appearance Approval & Publishing
    Workflow" (AC-6). Raised when a caller tries to `PATCH` a
    `CharacterAppearance` whose `status` is already `CANON` -- a
    published Appearance Bible is never edited in place; call
    `create_appearance_revision()` instead."""


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _character_name(canon, character_id: str) -> str:  # noqa: ANN001
    character = canon.entities.get(character_id)
    if character is None:
        return character_id
    return str(character.data.get("name") or character_id)


def _diversity_fields_from_data(data: dict[str, Any]) -> DiversityAttributesFields:
    block = data.get("diversity_attributes")
    block = block if isinstance(block, dict) else {}
    disability_traits = block.get("disability_traits")
    cultural_signifiers = block.get("cultural_signifiers")
    return DiversityAttributesFields(
        hair_texture=str(block.get("hair_texture") or ""),
        body_type=str(block.get("body_type") or ""),
        disability_traits=list(disability_traits) if isinstance(disability_traits, list) else [],
        cultural_signifiers=list(cultural_signifiers) if isinstance(cultural_signifiers, list) else [],
        # v1.9.0 -- "Character Diversity Attributes" (extension).
        eye_shape=str(block.get("eye_shape") or ""),
        age_range=str(block.get("age_range") or ""),
        hair_style=str(block.get("hair_style") or ""),
        hair_length=str(block.get("hair_length") or ""),
        nose_profile=str(block.get("nose_profile") or ""),
        lips=str(block.get("lips") or ""),
        jaw_shape=str(block.get("jaw_shape") or ""),
        cheekbones=str(block.get("cheekbones") or ""),
        freckles=str(block.get("freckles") or ""),
        facial_hair=str(block.get("facial_hair") or ""),
    )


def _diversity_block_for_write(fields: DiversityAttributesFields) -> dict[str, Any] | None:
    """`None` iff every sub-field is empty -- the service only ever
    writes a `diversity_attributes` key to disk when there's something
    real to say, keeping every pre-v1.6.8 CharacterAppearance (and any
    new one an author doesn't fill this section in for) byte-for-byte
    free of an empty placeholder block. v1.9.0 extends this with ten
    more optional sub-fields, same all-or-nothing-presence rule."""

    has_content = bool(
        fields.hair_texture.strip()
        or fields.body_type.strip()
        or fields.disability_traits
        or fields.cultural_signifiers
        or fields.eye_shape.strip()
        or fields.age_range.strip()
        or fields.hair_style.strip()
        or fields.hair_length.strip()
        or fields.nose_profile.strip()
        or fields.lips.strip()
        or fields.jaw_shape.strip()
        or fields.cheekbones.strip()
        or fields.freckles.strip()
        or fields.facial_hair.strip()
    )
    if not has_content:
        return None
    return {
        "hair_texture": fields.hair_texture.strip(),
        "body_type": fields.body_type.strip(),
        "disability_traits": list(fields.disability_traits),
        "cultural_signifiers": list(fields.cultural_signifiers),
        "eye_shape": fields.eye_shape.strip(),
        "age_range": fields.age_range.strip(),
        "hair_style": fields.hair_style.strip(),
        "hair_length": fields.hair_length.strip(),
        "nose_profile": fields.nose_profile.strip(),
        "lips": fields.lips.strip(),
        "jaw_shape": fields.jaw_shape.strip(),
        "cheekbones": fields.cheekbones.strip(),
        "freckles": fields.freckles.strip(),
        "facial_hair": fields.facial_hair.strip(),
    }


def _identity_lock_from_data(data: dict[str, Any]) -> IdentityLockModel | None:
    lock = data.get("identity_lock")
    if not isinstance(lock, dict) or not lock.get("locked"):
        return None
    return IdentityLockModel(
        locked=True,
        checksum=str(lock.get("checksum") or ""),
        locked_at=str(lock.get("locked_at") or ""),
        locked_by_take_id=str(lock.get("locked_by_take_id") or ""),
    )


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
        diversity_attributes=_diversity_fields_from_data(data),
    )


def _resolved_to_model(resolved: ResolvedAppearance) -> ResolvedAppearanceModel:
    diversity = (
        ResolvedDiversityAttributesModel(
            hair_texture=resolved.diversity.hair_texture,
            body_type=resolved.diversity.body_type,
            disability_traits=list(resolved.diversity.disability_traits),
            cultural_signifiers=list(resolved.diversity.cultural_signifiers),
            eye_shape=resolved.diversity.eye_shape,
            age_range=resolved.diversity.age_range,
            hair_style=resolved.diversity.hair_style,
            hair_length=resolved.diversity.hair_length,
            nose_profile=resolved.diversity.nose_profile,
            lips=resolved.diversity.lips,
            jaw_shape=resolved.diversity.jaw_shape,
            cheekbones=resolved.diversity.cheekbones,
            freckles=resolved.diversity.freckles,
            facial_hair=resolved.diversity.facial_hair,
        )
        if resolved.diversity is not None
        else None
    )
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
        diversity=diversity,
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

        approval_block = data.get("approval")
        approval = (
            ApprovalModel(
                approved_by=str(approval_block.get("approved_by") or ""),
                approved_at=str(approval_block.get("approved_at") or ""),
                revision=int(approval_block.get("revision") or 1),
                change_summary=str(approval_block.get("change_summary") or ""),
            )
            if isinstance(approval_block, dict)
            else None
        )

        existing_default: ExistingDefaultModel | None = None
        if str(data.get("status") or "") == "DRAFT":
            # v1.8.1 -- "Approve & Publish / Replace Default" (AC-12).
            # Only relevant while this record is still a Draft -- once
            # it's CANON, its own default-ness is fixed, and approving
            # it again is no longer possible anyway.
            conflict = existing_default_conflict(entity_id, canon=canon)
            if conflict is not None:
                existing_default = ExistingDefaultModel(
                    id=conflict.existing_default_id,
                    name=conflict.existing_default_name,
                )

        return CharacterAppearanceDetail(
            id=entity_id,
            status=str(data.get("status") or ""),
            is_default=entity_id == default_id,
            revision=int(data.get("revision") or 1),
            previous_revision_id=(str(data.get("previous_revision_id")) or None)
            if data.get("previous_revision_id")
            else None,
            approval=approval,
            fields=_fields_from_data(data),
            resolved=resolved,
            resolution_error=resolution_error,
            validation_warnings=_warnings_for(entity_id, canon),
            usage=_usage_for(entity_id, canon),
            identity_lock=_identity_lock_from_data(data),
            existing_default=existing_default,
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

        with open_canon_write(knowledge_root):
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

            diversity_block = _diversity_block_for_write(fields.diversity_attributes)
            if diversity_block is not None:
                entity["diversity_attributes"] = diversity_block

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

        # v1.8.0 -- "Character Appearance Approval & Publishing
        # Workflow" (AC-6). A published Appearance Bible is never
        # edited in place -- `create_appearance_revision()` is the
        # only path from here.
        if entity.data.get("status") == "CANON":
            raise CharacterAppearanceCanonImmutableError(
                f"CharacterAppearance '{appearance_id}' is CANON and can't "
                "be edited directly -- create a revision first."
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

        # v1.6.8 -- "Character Diversity Attributes". `identity_lock`
        # (if present) is deliberately never touched here -- this
        # method only ever mutates the governed-fields keys above,
        # never `identity_lock`, which only `artwork.pipeline.
        # publish_take()` is allowed to write. If this edit changes an
        # identity-defining field on an already-locked Appearance, the
        # mismatch surfaces the next time `forge validate` runs with
        # `CharacterIdentityLockValidator` enabled, or the next time a
        # take from this Appearance is published.
        diversity_block = _diversity_block_for_write(fields.diversity_attributes)
        if diversity_block is not None:
            data["diversity_attributes"] = diversity_block
        else:
            data.pop("diversity_attributes", None)

        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_character_appearance(appearance_id)

    def get_vocabulary(self) -> CharacterAppearanceVocabulary:
        """The single authoritative controlled vocabulary for the
        `diversity_attributes` block's closed-vocabulary sub-fields
        (`hair_texture`/`body_type`/`eye_shape`/`age_range` as of
        v1.9.0) -- see `CharacterAppearanceVocabulary`'s own docstring.
        Also includes `skin_tone` under the same response, even though
        that's a pre-existing top-level governed field, not a
        `diversity_attributes` sub-field -- v1.9.0's advisory skin tone
        vocabulary (`SUPPORTED_SKIN_TONE_CATEGORIES`) needs a picker
        source too, and this is the one vocabulary endpoint the Studio
        already calls."""

        fields = {field: list(values) for field, values in DIVERSITY_ATTRIBUTE_VOCABULARY.items()}
        fields["skin_tone"] = list(SUPPORTED_SKIN_TONE_CATEGORIES)
        return CharacterAppearanceVocabulary(fields=fields)

    def validate_appearance_approval(self, appearance_id: str) -> list[ApprovalDiagnosticModel]:
        """Every reason Approve would currently refuse this Appearance
        Bible -- read-only, exposed separately from `approve_
        character_appearance()` so the Studio can show these *before*
        the user even attempts to approve (AC-3, AC-9)."""

        canon = CanonLoader().load(_knowledge_root())
        diagnostics = validate_for_approval(appearance_id, canon=canon)
        return [
            ApprovalDiagnosticModel(code=d.code, message=d.message) for d in diagnostics
        ]

    def approve_character_appearance(
        self,
        appearance_id: str,
        *,
        approved_by: str,
        change_summary: str | None = None,
        make_default: bool | None = None,
    ) -> CharacterAppearanceDetail:
        """The only way a Draft Appearance Bible becomes CANON
        (AC-2/AC-5): validates first, writes the `approval` audit
        block, and resolves default-appearance designation (AC-7,
        AC-11, AC-12 -- see `numeria_forge.appearance.
        approve_appearance()`'s own docstring for the exact
        `make_default` rule). `AppearanceWorkflowError` (wrong
        starting status, failed validation) is left for the router to
        translate into an HTTP error -- this method never swallows
        it."""

        approve_appearance(
            knowledge_root=_knowledge_root(),
            appearance_id=appearance_id,
            approved_by=approved_by,
            change_summary=change_summary,
            make_default=make_default,
        )
        graph_service.refresh()
        return self.get_character_appearance(appearance_id)

    def create_appearance_revision(self, appearance_id: str) -> CharacterAppearanceDetail:
        """The only way an already-CANON Appearance Bible is ever
        edited (AC-6): writes a brand-new DRAFT `CharacterAppearance`
        seeded from the CANON original's governed fields, leaving the
        original completely untouched."""

        new_entity = create_revision(
            knowledge_root=_knowledge_root(), appearance_id=appearance_id
        )
        graph_service.refresh()
        return self.get_character_appearance(new_entity.id)

    def get_appearance_history(
        self, appearance_id: str
    ) -> list[CharacterAppearanceRevisionSummary]:
        """Every revision in this Appearance Bible's chain, oldest
        first (AC-8: "previous revisions remain accessible via
        version history")."""

        canon = CanonLoader().load(_knowledge_root())
        chain = revision_history(appearance_id, canon=canon)

        summaries: list[CharacterAppearanceRevisionSummary] = []
        for entity in chain:
            approval_block = entity.data.get("approval")
            approval = (
                ApprovalModel(
                    approved_by=str(approval_block.get("approved_by") or ""),
                    approved_at=str(approval_block.get("approved_at") or ""),
                    revision=int(approval_block.get("revision") or 1),
                    change_summary=str(approval_block.get("change_summary") or ""),
                )
                if isinstance(approval_block, dict)
                else None
            )
            summaries.append(
                CharacterAppearanceRevisionSummary(
                    id=entity.id,
                    status=str(entity.data.get("status") or ""),
                    revision=int(entity.data.get("revision") or 1),
                    is_default=bool(entity.data.get("is_default") or False),
                    approval=approval,
                )
            )
        return summaries


character_appearance_service = CharacterAppearanceService()
