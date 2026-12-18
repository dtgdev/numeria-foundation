"""Backend for `/api/character-dna` (v2.7.1 -- "Character DNA Studio
UI"). A thin CRUD/preview layer over `numeria_forge.character_dna` --
mirrors `app.services.character_appearance_service`'s own shape and
its own governing rule: this module never reimplements what
"resolved," "valid," "locked," or "ready" means; every one of those
questions is answered by calling into the real backend package this
release's PRD explicitly says must stay untouched
(`numeria_forge.character_dna.resolver` /`.workflow` /`.readiness`
/`.identity_lock`).

One deliberate structural difference from `character_appearance_
service`, because `CharacterDna` itself works differently (see
`numeria_forge.character_dna.workflow`'s own module docstring): a
CANON `CharacterDna` is only *partially* locked, not fully immutable.
`update_character_dna()` below is the one place that distinction is
actually enforced -- it always allows the write unless the diff
touches a `LOCKED_FIELDS` entry on an already-CANON record, in which
case it raises `CharacterDnaLockedFieldError` instead of silently
either blocking the whole edit or silently overwriting a locked
field.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.integrity import open_canon_write
from numeria_forge.character_dna import (
    ApprovalDiagnostic,
    DnaResolutionError,
    DnaWorkflowError,
    approve_dna,
    compute_dna_readiness,
    create_revision,
    existing_default_conflict,
    find_dna_for_character,
    locked_field_changed,
    resolve_character_dna,
    revision_history,
    validate_for_approval,
)
from numeria_forge.character_dna.identity_lock import LOCKED_FIELDS
from numeria_forge.character_dna.vocabulary import (
    AGE_CATEGORY_OPTIONS,
    BODY_BUILD_OPTIONS,
    CLOTHING_ARCHETYPE_OPTIONS,
    ETHNICITY_OPTIONS,
    EYE_COLOR_OPTIONS,
    GENDER_OPTIONS,
    HAIR_COLOR_OPTIONS,
    HAIR_STYLE_OPTIONS,
    HUMOR_LEVEL_OPTIONS,
    LEADERSHIP_STYLE_OPTIONS,
    SKIN_TONE_OPTIONS,
    SPECIES_OPTIONS,
    SPEECH_STYLE_OPTIONS,
)
from numeria_forge.commands._workspace_shared import next_entity_id, slugify, write_entity
from numeria_forge.domain.canon.loader import CanonLoader

from app.core.canon_writes import rewrite_record
from app.core import repository_root
from app.models.character_dna import (
    ApprovalDiagnosticModel,
    ApprovalModel,
    BiologicalVisualFields,
    CanonIdentityFields,
    CharacterDnaDetail,
    CharacterDnaGovernedFields,
    CharacterDnaRevisionSummary,
    CharacterDnaVocabulary,
    CharacterOption,
    ClothingIdentityFields,
    CreateCharacterDnaRequest,
    DnaReadinessModel,
    DownstreamIntegrationStatus,
    ExistingDefaultModel,
    LockedFieldModel,
    PersonalityDnaFields,
    UpdateCharacterDnaRequest,
)
from app.services import graph_service

COLLECTION = "character-dna"

#: PRD Task 4's "Downstream Integration" panel, computed from actual
#: codebase wiring documented in `docs/architecture/CHARACTER_DNA.md`
#: ("Task 3" and "Declined, with reasons") -- identical for every
#: record, since it describes what the *system* currently does, not
#: anything about this particular DNA record. Updated only when the
#: real wiring changes.
_DOWNSTREAM_INTEGRATION: tuple[DownstreamIntegrationStatus, ...] = (
    DownstreamIntegrationStatus(
        label="Artwork Prompt Integration",
        status="Active",
        detail=(
            "build_portrait_prompt() folds a resolved Character DNA into "
            "every governed portrait prompt (prompt version 1.6), and "
            "artwork.pipeline.generate_take() auto-resolves a Character's "
            "default CANON DNA record with no caller changes required."
        ),
    ),
    DownstreamIntegrationStatus(
        label="Voice Defaults",
        status="Partial",
        detail=(
            "voice.pipeline.generate_take() merges gender, approximate age, "
            "speech style, and emotional tone from DNA underneath whatever "
            "voice_params the caller already supplied -- only those four "
            "fields, not the full Personality DNA section."
        ),
    ),
    DownstreamIntegrationStatus(
        label="Animation Defaults",
        status="Not connected",
        detail=(
            "resolve_animation_identity_defaults_from_dna() exists and is "
            "tested, but isn't wired into numeria_forge.animation.resolver "
            "yet."
        ),
    ),
    DownstreamIntegrationStatus(
        label="Story Context",
        status="Not connected",
        detail=(
            "resolve_story_defaults_from_dna() exists and is tested, but no "
            "Story-facing compiler stage reads Character-level fields at "
            "all yet."
        ),
    ),
    DownstreamIntegrationStatus(
        label="Cosmos Identity",
        status="Not connected",
        detail=(
            "Cosmos galaxy/constellation assignment is still a hardcoded "
            "frontend lookup table, not Canon-backed -- DNA's own "
            "identity.galaxy/identity.constellation fields aren't read by "
            "Cosmos yet."
        ),
    ),
)


class CharacterDnaNotFoundError(LookupError):
    """No `CharacterDna` exists with the requested id."""


class CharacterNotFoundError(LookupError):
    """No `Character` exists with the requested id."""


class CharacterDnaAlreadyExistsError(ValueError):
    """v2.7.1 AC-6 ("No duplicate DNA record can be created
    accidentally"): raised when `create_character_dna()` is asked to
    create a DNA record for a Character that already has one
    (DRAFT or CANON)."""


class CharacterDnaLockedFieldError(ValueError):
    """Raised when `update_character_dna()` is asked to change one of
    the ten `LOCKED_FIELDS` on an already-CANON record -- the one
    place Task 2's "Locked fields cannot be modified through UI
    workarounds" acceptance criterion is actually enforced. Carries
    the specific locked field names that triggered it."""

    def __init__(self, changed_fields: tuple[str, ...]) -> None:
        self.changed_fields = changed_fields
        super().__init__(
            "This Character DNA is part of published Canon. Changing "
            f"{', '.join(changed_fields)} requires a Character DNA "
            "Revision."
        )


def _knowledge_root() -> Path:
    return repository_root() / "knowledge"


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _character_name(canon, character_id: str) -> str:  # noqa: ANN001
    character = canon.entities.get(character_id)
    if character is None:
        return character_id
    return str(character.data.get("name") or character_id)


def _find_studio_dna_id(character_id: str, *, canon) -> str | None:  # noqa: ANN001
    """v2.8.2 -- "Character DNA Studio Load Fix". The Studio tab's
    own "does an editable DNA record already exist for this
    Character" lookup -- distinct from `find_dna_for_character()`
    (which only ever resolves a *CANON* record, for downstream
    generation/consumption). A brand-new DRAFT has no CANON sibling
    yet, so that resolver correctly returns `None` for it -- but the
    Studio tab still needs to load and let the author keep editing
    that exact DRAFT, not offer a "Create" button that
    `create_character_dna()`'s own duplicate guard will then
    correctly refuse with a 409. Mirrors that guard's own query
    (every CharacterDna whose character.id matches) exactly, so
    "the Studio can load it" and "creating a second one is blocked"
    always agree with each other."""

    candidates = tuple(
        entity
        for entity in canon.by_type("CharacterDna")
        if isinstance(entity.data.get("character"), dict)
        and str(entity.data["character"].get("id") or "") == character_id
    )
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0].id

    # More than one record for a single Character only happens
    # mid-revision -- create_dna_revision() intentionally leaves the
    # original CANON record untouched while a new DRAFT is authored
    # (see workflow.create_revision()'s own docstring). Show whichever
    # DRAFT is newest -- that's the one the author is actively working
    # on -- and only fall back to the CANON resolver if none of the
    # candidates is currently a DRAFT.
    drafts = [entity for entity in candidates if entity.get("status") == "DRAFT"]
    if drafts:
        newest = max(drafts, key=lambda entity: int(entity.data.get("revision") or 1))
        return newest.id
    return find_dna_for_character(character_id, canon=canon)


def _string_list(value: object) -> list[str]:
    return list(value) if isinstance(value, list) else []


def _fields_from_data(data: dict[str, Any]) -> CharacterDnaGovernedFields:
    character = data.get("character")
    character_id = str(character.get("id") or "") if isinstance(character, dict) else ""
    identity = data.get("identity") if isinstance(data.get("identity"), dict) else {}
    biology = data.get("biology") if isinstance(data.get("biology"), dict) else {}
    appearance = data.get("appearance") if isinstance(data.get("appearance"), dict) else {}
    clothing = data.get("clothing") if isinstance(data.get("clothing"), dict) else {}
    personality = data.get("personality") if isinstance(data.get("personality"), dict) else {}

    return CharacterDnaGovernedFields(
        name=str(data.get("name") or ""),
        character_id=character_id,
        identity=CanonIdentityFields(
            canonical_name=str(identity.get("canonical_name") or ""),
            alias=str(identity.get("alias") or ""),
            hero_title=str(identity.get("hero_title") or ""),
            role=str(identity.get("role") or ""),
            mathematical_domain=str(identity.get("mathematical_domain") or ""),
            galaxy=str(identity.get("galaxy") or ""),
            constellation=str(identity.get("constellation") or ""),
            mathematical_symbol=str(identity.get("mathematical_symbol") or ""),
            core_mission=str(identity.get("core_mission") or ""),
            archetype=str(identity.get("archetype") or ""),
        ),
        biological_visual=BiologicalVisualFields(
            species=str(biology.get("species") or ""),
            gender=str(biology.get("gender") or ""),
            ethnicity=str(biology.get("ethnicity") or ""),
            age_category=str(biology.get("age_category") or ""),
            approximate_age=str(biology.get("approximate_age") or ""),
            distinctive_features=_string_list(biology.get("distinctive_features")),
            height=str(appearance.get("height") or ""),
            body_build=str(appearance.get("body_build") or ""),
            skin_tone=str(appearance.get("skin_tone") or ""),
            hair_color=str(appearance.get("hair_color") or ""),
            hair_style=str(appearance.get("hair_style") or ""),
            eye_color=str(appearance.get("eye_color") or ""),
            facial_hair=str(appearance.get("facial_hair") or ""),
        ),
        clothing=ClothingIdentityFields(
            signature_outfit=str(clothing.get("signature_outfit") or ""),
            primary_colors=_string_list(clothing.get("primary_colors")),
            secondary_colors=_string_list(clothing.get("secondary_colors")),
            footwear=str(clothing.get("footwear") or ""),
            accessories=_string_list(clothing.get("accessories")),
            symbols=_string_list(clothing.get("symbols")),
            jewelry=_string_list(clothing.get("jewelry")),
            cape=str(clothing.get("cape") or ""),
            hat=str(clothing.get("hat") or ""),
            weapons=_string_list(clothing.get("weapons")),
            mathematical_artifact=str(clothing.get("mathematical_artifact") or ""),
        ),
        personality=PersonalityDnaFields(
            core_personality=str(personality.get("core_personality") or ""),
            strengths=_string_list(personality.get("strengths")),
            weaknesses=_string_list(personality.get("weaknesses")),
            leadership_style=str(personality.get("leadership_style") or ""),
            speech_style=str(personality.get("speech_style") or ""),
            humor=str(personality.get("humor") or ""),
            emotional_tone=str(personality.get("emotional_tone") or ""),
            motivation=str(personality.get("motivation") or ""),
            fear=str(personality.get("fear") or ""),
            greatest_goal=str(personality.get("greatest_goal") or ""),
        ),
    )


def _blocks_for_write(fields: CharacterDnaGovernedFields) -> dict[str, dict[str, Any]]:
    bv = fields.biological_visual
    return {
        "identity": {
            "canonical_name": fields.identity.canonical_name.strip(),
            "alias": fields.identity.alias.strip(),
            "hero_title": fields.identity.hero_title.strip(),
            "role": fields.identity.role.strip(),
            "mathematical_domain": fields.identity.mathematical_domain.strip(),
            "galaxy": fields.identity.galaxy.strip(),
            "constellation": fields.identity.constellation.strip(),
            "mathematical_symbol": fields.identity.mathematical_symbol.strip(),
            "core_mission": fields.identity.core_mission.strip(),
            "archetype": fields.identity.archetype.strip(),
        },
        "biology": {
            "species": bv.species.strip(),
            "gender": bv.gender.strip(),
            "ethnicity": bv.ethnicity.strip(),
            "age_category": bv.age_category.strip(),
            "approximate_age": bv.approximate_age.strip(),
            "distinctive_features": list(bv.distinctive_features),
        },
        "appearance": {
            "height": bv.height.strip(),
            "body_build": bv.body_build.strip(),
            "skin_tone": bv.skin_tone.strip(),
            "hair_color": bv.hair_color.strip(),
            "hair_style": bv.hair_style.strip(),
            "eye_color": bv.eye_color.strip(),
            "facial_hair": bv.facial_hair.strip(),
        },
        "clothing": {
            "signature_outfit": fields.clothing.signature_outfit.strip(),
            "primary_colors": list(fields.clothing.primary_colors),
            "secondary_colors": list(fields.clothing.secondary_colors),
            "footwear": fields.clothing.footwear.strip(),
            "accessories": list(fields.clothing.accessories),
            "symbols": list(fields.clothing.symbols),
            "jewelry": list(fields.clothing.jewelry),
            "cape": fields.clothing.cape.strip(),
            "hat": fields.clothing.hat.strip(),
            "weapons": list(fields.clothing.weapons),
            "mathematical_artifact": fields.clothing.mathematical_artifact.strip(),
        },
        "personality": {
            "core_personality": fields.personality.core_personality.strip(),
            "strengths": list(fields.personality.strengths),
            "weaknesses": list(fields.personality.weaknesses),
            "leadership_style": fields.personality.leadership_style.strip(),
            "speech_style": fields.personality.speech_style.strip(),
            "humor": fields.personality.humor.strip(),
            "emotional_tone": fields.personality.emotional_tone.strip(),
            "motivation": fields.personality.motivation.strip(),
            "fear": fields.personality.fear.strip(),
            "greatest_goal": fields.personality.greatest_goal.strip(),
        },
    }


def _locked_fields_from_data(data: dict[str, Any]) -> list[LockedFieldModel]:
    result: list[LockedFieldModel] = []
    for block_name, field_name in LOCKED_FIELDS:
        block = data.get(block_name)
        block = block if isinstance(block, dict) else {}
        result.append(
            LockedFieldModel(
                block=block_name,
                field=field_name,
                label=field_name.replace("_", " ").title(),
                value=str(block.get(field_name) or ""),
            )
        )
    return result


def _readiness_model(data: dict[str, Any]) -> DnaReadinessModel:
    readiness = compute_dna_readiness(data)
    next_action = (
        readiness.missing[0]
        if readiness.missing
        else "Character DNA is fully ready -- no action needed."
    )
    return DnaReadinessModel(
        identity_pct=readiness.identity_pct,
        appearance_pct=readiness.appearance_pct,
        clothing_pct=readiness.clothing_pct,
        personality_pct=readiness.personality_pct,
        voice_defaults_status=readiness.voice_defaults_status,
        generation_ready_pct=readiness.generation_ready_pct,
        missing=list(readiness.missing),
        next_action=next_action,
    )


def _warnings_for(entity_id: str, canon) -> list[str]:  # noqa: ANN001
    from numeria_forge.domain.canon.validation.character_dna import CharacterDnaValidator
    from numeria_forge.domain.canon.validation.context import ValidationContext

    result = CharacterDnaValidator().validate(ValidationContext(canon=canon))
    return [
        diagnostic.message
        for diagnostic in result.diagnostics
        if f"'{entity_id}'" in diagnostic.message
    ]


class CharacterDnaService:
    def list_characters(self) -> list[CharacterOption]:
        canon = CanonLoader().load(_knowledge_root())
        return sorted(
            (
                CharacterOption(id=entity.id, name=str(entity.data.get("name") or entity.id))
                for entity in canon.by_type("Character")
            ),
            key=lambda option: option.name,
        )

    def get_vocabulary(self) -> CharacterDnaVocabulary:
        return CharacterDnaVocabulary(
            species=list(SPECIES_OPTIONS),
            gender=list(GENDER_OPTIONS),
            ethnicity=list(ETHNICITY_OPTIONS),
            age_category=list(AGE_CATEGORY_OPTIONS),
            body_build=list(BODY_BUILD_OPTIONS),
            skin_tone=list(SKIN_TONE_OPTIONS),
            eye_color=list(EYE_COLOR_OPTIONS),
            hair_color=list(HAIR_COLOR_OPTIONS),
            hair_style=list(HAIR_STYLE_OPTIONS),
            clothing_archetype=list(CLOTHING_ARCHETYPE_OPTIONS),
            leadership_style=list(LEADERSHIP_STYLE_OPTIONS),
            speech_style=list(SPEECH_STYLE_OPTIONS),
            humor_level=list(HUMOR_LEVEL_OPTIONS),
        )

    def get_dna_for_character(self, character_id: str) -> CharacterDnaDetail | None:
        """`None` iff no `CharacterDna` record -- DRAFT or CANON --
        exists at all for this Character -- the Studio tab's own "no
        DNA record exists yet" empty-state trigger (AC: "Characters
        without DNA receive a clear creation path"). v2.8.2 fix: uses
        `_find_studio_dna_id()`, not the CANON-only `find_dna_for_
        character()` resolver -- a Character whose only DNA record is
        still a DRAFT was previously invisible to this tab entirely,
        which meant clicking "Create" hit `create_character_dna()`'s
        own duplicate guard and failed with a 409."""

        canon = CanonLoader().load(_knowledge_root())
        dna_id = _find_studio_dna_id(character_id, canon=canon)
        if dna_id is None:
            return None
        return self._detail_for(dna_id, canon.entities[dna_id].data, canon)

    def get_character_dna(self, dna_id: str) -> CharacterDnaDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(dna_id)
        if entity is None or entity.type != "CharacterDna":
            raise CharacterDnaNotFoundError(f"No CharacterDna found with id '{dna_id}'.")
        return self._detail_for(entity.id, entity.data, canon)

    def _detail_for(self, entity_id: str, data: dict[str, Any], canon) -> CharacterDnaDetail:  # noqa: ANN001
        character = data.get("character")
        character_id = str(character.get("id") or "") if isinstance(character, dict) else ""

        approval_block = data.get("governance")
        approval = (
            ApprovalModel(
                approved_by=str(approval_block.get("approved_by") or ""),
                approved_at=str(approval_block.get("approved_at") or ""),
                revision=int(approval_block.get("revision") or 1),
                change_summary=str(approval_block.get("change_summary") or ""),
            )
            if isinstance(approval_block, dict) and approval_block.get("approved_by")
            else None
        )

        existing_default: ExistingDefaultModel | None = None
        if str(data.get("status") or "") == "DRAFT":
            conflict = existing_default_conflict(entity_id, canon=canon)
            if conflict is not None:
                existing_default = ExistingDefaultModel(
                    id=conflict.existing_default_id,
                    name=conflict.existing_default_name,
                )

        status = str(data.get("status") or "")

        return CharacterDnaDetail(
            id=entity_id,
            character_id=character_id,
            character_name=_character_name(canon, character_id),
            status=status,
            is_default=bool(data.get("is_default") or False),
            revision=int(data.get("revision") or 1),
            previous_revision_id=(str(data.get("previous_revision_id")) or None)
            if data.get("previous_revision_id")
            else None,
            approval=approval,
            fields=_fields_from_data(data),
            locked_fields=_locked_fields_from_data(data),
            identity_locked=status == "CANON",
            validation_warnings=_warnings_for(entity_id, canon),
            existing_default=existing_default,
            readiness=_readiness_model(data),
            downstream_integration=list(_DOWNSTREAM_INTEGRATION),
            raw_data=data,
        )

    def create_character_dna(self, request: CreateCharacterDnaRequest) -> CharacterDnaDetail:
        """AC-6 ("No duplicate DNA record can be created
        accidentally"): refuses if this Character already has any
        `CharacterDna` record at all (DRAFT or CANON), not just a
        resolvable default one -- creating a second DRAFT for a
        Character that already has one in progress is exactly the
        accidental-duplicate case this guards against."""

        knowledge_root = _knowledge_root()
        canon = CanonLoader().load(knowledge_root)

        character = canon.entities.get(request.character_id)
        if character is None or character.type != "Character":
            raise CharacterNotFoundError(f"No Character found with id '{request.character_id}'.")

        existing = [
            entity
            for entity in canon.by_type("CharacterDna")
            if isinstance(entity.data.get("character"), dict)
            and str(entity.data["character"].get("id") or "") == request.character_id
        ]
        if existing:
            raise CharacterDnaAlreadyExistsError(
                f"Character '{request.character_id}' already has "
                f"{len(existing)} CharacterDna record(s) -- edit or approve "
                "the existing one, or create a revision, instead of "
                "creating a second."
            )

        character_name = str(character.data.get("name") or request.character_id)
        name = request.name or f"{character_name} -- Character DNA"
        with open_canon_write(knowledge_root):
            entity_id = next_entity_id(knowledge_root, "CharacterDna")
            slug = slugify(name)

            # v2.8.1 -- "Character DNA Canon-Seeded Identity". Seed Canon
            # Identity's three most load-bearing fields directly from the
            # real Character Canon record this DNA belongs to, rather than
            # leaving a brand-new DRAFT's "Who are they?" page entirely
            # blank -- `canonical_name`/`role`/`mathematical_domain` all
            # already exist on `Character` (see knowledge/characters/*/
            # entity.yaml's own `name`/`role`/`mathematicalDomain` fields),
            # so copying them here is never a guess, only ever real Canon
            # data the author can still freely edit or clear. `role`/
            # `mathematical_domain` are only set if the Character actually
            # carries them -- never fabricated as empty strings.
            character_role = str(character.data.get("role") or "").strip()
            character_domain = str(character.data.get("mathematicalDomain") or "").strip()
            identity_seed: dict[str, Any] = {"canonical_name": character_name}
            if character_role:
                identity_seed["role"] = character_role
            if character_domain:
                identity_seed["mathematical_domain"] = character_domain

            entity: dict[str, Any] = {
                "id": entity_id,
                "name": name,
                "type": "CharacterDna",
                "status": "DRAFT",
                "version": "1.0.0",
                "slug": slug,
                "character": {"id": request.character_id},
                "is_default": False,
                "revision": 1,
                "identity": identity_seed,
                "biology": {},
                "appearance": {},
                "clothing": {},
                "personality": {},
            }

            write_entity(
                knowledge_root,
                collection=COLLECTION,
                entity_id=entity_id,
                slug=slug,
                yaml_body=_dump(entity),
            )
        graph_service.refresh()

        return self.get_character_dna(entity_id)

    def update_character_dna(
        self, dna_id: str, request: UpdateCharacterDnaRequest
    ) -> CharacterDnaDetail:
        canon = CanonLoader().load(_knowledge_root())
        entity = canon.entities.get(dna_id)
        if entity is None or entity.type != "CharacterDna":
            raise CharacterDnaNotFoundError(f"No CharacterDna found with id '{dna_id}'.")

        new_blocks = _blocks_for_write(request.fields)
        after = dict(entity.data)
        after.update(new_blocks)

        if entity.data.get("status") == "CANON":
            changed = locked_field_changed(entity.data, after)
            if changed:
                raise CharacterDnaLockedFieldError(changed)

        data = dict(entity.data)
        data["name"] = request.fields.name or data.get("name")
        data.update(new_blocks)

        rewrite_record(entity.source_path, _dump(data), entity.id)
        graph_service.refresh()

        return self.get_character_dna(dna_id)

    def validate_dna_approval(self, dna_id: str) -> list[ApprovalDiagnosticModel]:
        canon = CanonLoader().load(_knowledge_root())
        diagnostics: tuple[ApprovalDiagnostic, ...] = validate_for_approval(dna_id, canon=canon)
        return [ApprovalDiagnosticModel(code=d.code, message=d.message) for d in diagnostics]

    def approve_character_dna(
        self,
        dna_id: str,
        *,
        approved_by: str,
        change_summary: str | None = None,
        make_default: bool | None = None,
    ) -> CharacterDnaDetail:
        approve_dna(
            knowledge_root=_knowledge_root(),
            dna_id=dna_id,
            approved_by=approved_by,
            change_summary=change_summary,
            make_default=make_default,
        )
        graph_service.refresh()
        return self.get_character_dna(dna_id)

    def create_dna_revision(
        self, dna_id: str, *, reason: str | None = None, approved_by: str | None = None
    ) -> CharacterDnaDetail:
        new_entity = create_revision(
            knowledge_root=_knowledge_root(), dna_id=dna_id, reason=reason, approved_by=approved_by
        )
        graph_service.refresh()
        return self.get_character_dna(new_entity.id)

    def get_dna_history(self, dna_id: str) -> list[CharacterDnaRevisionSummary]:
        canon = CanonLoader().load(_knowledge_root())
        chain = revision_history(dna_id, canon=canon)

        summaries: list[CharacterDnaRevisionSummary] = []
        for entity in chain:
            governance_block = entity.data.get("governance")
            approval = (
                ApprovalModel(
                    approved_by=str(governance_block.get("approved_by") or ""),
                    approved_at=str(governance_block.get("approved_at") or ""),
                    revision=int(governance_block.get("revision") or 1),
                    change_summary=str(governance_block.get("change_summary") or ""),
                )
                if isinstance(governance_block, dict) and governance_block.get("approved_by")
                else None
            )
            summaries.append(
                CharacterDnaRevisionSummary(
                    id=entity.id,
                    status=str(entity.data.get("status") or ""),
                    revision=int(entity.data.get("revision") or 1),
                    is_default=bool(entity.data.get("is_default") or False),
                    approval=approval,
                )
            )
        return summaries


character_dna_service = CharacterDnaService()
