"""Backend for `/api/voice-authoring` (v0.65.0 -- "Canon Authoring
Studio"). Closes the loop `docs/architecture/VOICE_GENERATION_PIPELINE.md`
left as a CLI-only surface at v0.64.0: Author -> Generate -> Review ->
Approve -> Compile -> Experience, now reachable from Studio instead of
only `forge voice`.

Two kinds of write happen here, deliberately handled differently:

- Editing a Character's `voice:` block or an existing `VoiceLine`'s
  fields is a direct read-modify-write against that entity's own
  `entity.yaml`, the same `yaml.safe_load` -> mutate dict ->
  `yaml.safe_dump` shape `numeria_forge.voice.pipeline._rewrite_take`
  already established for VoiceTake records, applied one level up.
- Generating, approving, rejecting, and publishing a take is not
  reimplemented here -- every one of those calls straight into
  `numeria_forge.voice.pipeline`, the same module `forge voice`
  itself wraps, so Studio and the CLI can never disagree about what
  "approved" or "published" means or which hard gates apply.

Every write ends with `graph_service.refresh()` so the generic
`/api/graph/*` read endpoints (and every Studio surface built on
`useStudio()`) see the change immediately, matching every existing
creator service's own convention.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from numeria_forge.voice import pipeline as voice_pipeline
from numeria_forge.voice.providers import LocalToneSynthesizerProvider

from app.core import repository_root
from app.models.voice_authoring import (
    CreateVoiceLineRequest,
    GenerateAudioResponse,
    PublishedVoiceLine,
    TakeActionResponse,
    UpdateVoiceLineRequest,
    VoiceBlockUpdate,
    VoiceLineDetail,
    VoiceTakeSummary,
)
from app.services import graph_service
from app.services.creator_service import load_yaml_mapping, slugify

VOICE_LINE_ID_PATTERN = re.compile(r"^NUM-VOICE-(\d{6})$")
RELATIONSHIP_ID_PATTERN = re.compile(r"^NUM-REL-(\d{6})$")


class CharacterNotFoundError(LookupError):
    """No Character exists with the requested id."""


class VoiceLineNotFoundError(LookupError):
    """No VoiceLine exists with the requested id."""


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


class VoiceAuthoringService:
    def _knowledge_root(self) -> Path:
        return repository_root() / "knowledge"

    def _character_entity_path(self, character_id: str) -> Path:
        entity = graph_service.get_entity(character_id)

        if entity is None or entity.type != "Character":
            raise CharacterNotFoundError(
                f"No Character found with id '{character_id}'."
            )

        return repository_root() / entity.path

    def _voice_line_entity_path(self, voice_line_id: str) -> Path:
        entity = graph_service.get_entity(voice_line_id)

        if entity is None or entity.type != "VoiceLine":
            raise VoiceLineNotFoundError(
                f"No VoiceLine found with id '{voice_line_id}'."
            )

        return repository_root() / entity.path

    # ------------------------------------------------- voice: block

    def get_voice_block(self, character_id: str) -> dict[str, Any]:
        data = load_yaml_mapping(self._character_entity_path(character_id))
        block = data.get("voice")
        return block if isinstance(block, dict) else {}

    def update_voice_block(
        self, character_id: str, update: VoiceBlockUpdate
    ) -> dict[str, Any]:
        path = self._character_entity_path(character_id)
        data = load_yaml_mapping(path)
        data["voice"] = update.model_dump()
        path.write_text(_dump(data), encoding="utf-8")
        graph_service.refresh()
        return data["voice"]

    # ------------------------------------------------------- ids

    def next_voice_line_id(self) -> str:
        highest = 0

        for entity in graph_service.get_entities():
            if entity.type != "VoiceLine":
                continue

            match = VOICE_LINE_ID_PATTERN.fullmatch(entity.id)

            if match:
                highest = max(highest, int(match.group(1)))

        return f"NUM-VOICE-{highest + 1:06d}"

    def next_relationship_id(self) -> str:
        highest = 0

        for relationship in graph_service.get_relationships():
            match = RELATIONSHIP_ID_PATTERN.fullmatch(relationship.id)

            if match:
                highest = max(highest, int(match.group(1)))

        return f"NUM-REL-{highest + 1:06d}"

    # ------------------------------------------------- VoiceLine CRUD

    def create_voice_line(
        self, request: CreateVoiceLineRequest
    ) -> PublishedVoiceLine:
        character = graph_service.get_entity(request.character_id)

        if character is None or character.type != "Character":
            raise CharacterNotFoundError(
                f"No Character found with id '{request.character_id}'."
            )

        voice_line_id = self.next_voice_line_id()
        name = request.name or f"{character.name} -- Signature Line"
        slug = slugify(name)

        directory = self._knowledge_root() / "voice" / f"{voice_line_id}-{slug}"

        if directory.exists():
            raise FileExistsError(
                f"VoiceLine directory already exists: {directory}"
            )

        directory.mkdir(parents=True, exist_ok=False)

        entity = {
            "id": voice_line_id,
            "name": name,
            "type": "VoiceLine",
            "status": "CANON",
            "version": "1.0.0",
            "slug": slug,
            "character": {"id": request.character_id},
            "approval_status": "draft",
            "line_slot": False,
            "script": request.script,
            "fallback_text": request.fallback_text,
            "provenance": {
                "source": "authored",
                "generator": None,
                "recorded_by": None,
            },
            "audio_path": "",
            "notes": "",
        }

        entity_path = directory / "entity.yaml"

        try:
            entity_path.write_text(_dump(entity), encoding="utf-8")

            relationship_id = self.next_relationship_id()
            relationship_dir = (
                self._knowledge_root()
                / "relationships"
                / f"{relationship_id}-has_voice_line-{slug}"
            )
            relationship_dir.mkdir(parents=True, exist_ok=False)

            relationship = {
                "id": relationship_id,
                "type": "HAS_VOICE_LINE",
                "status": "CANON",
                "version": "1.0.0",
                "source": {
                    "id": request.character_id,
                    "type": "Character",
                    "name": character.name,
                },
                "target": {
                    "id": voice_line_id,
                    "type": "VoiceLine",
                    "name": name,
                },
                "description": f"{character.name}'s {name}.",
            }
            (relationship_dir / "entity.yaml").write_text(
                _dump(relationship), encoding="utf-8"
            )
        except Exception:
            if entity_path.exists():
                entity_path.unlink()

            if directory.exists() and not any(directory.iterdir()):
                directory.rmdir()

            raise

        graph_service.refresh()

        return PublishedVoiceLine(
            id=voice_line_id,
            name=name,
            path=str(entity_path.relative_to(repository_root())),
            message="VoiceLine published to the Numeria canon.",
        )

    def update_voice_line(
        self, voice_line_id: str, update: UpdateVoiceLineRequest
    ) -> dict[str, Any]:
        path = self._voice_line_entity_path(voice_line_id)
        data = load_yaml_mapping(path)

        if update.script is not None:
            data["script"] = update.script

        if update.fallback_text is not None:
            data["fallback_text"] = update.fallback_text

        if update.notes is not None:
            data["notes"] = update.notes

        if update.approval_status is not None:
            data["approval_status"] = update.approval_status

        if update.line_slot is not None:
            data["line_slot"] = update.line_slot

        path.write_text(_dump(data), encoding="utf-8")
        graph_service.refresh()

        if update.line_slot is True:
            character_id = (data.get("character") or {}).get("id")

            if character_id:
                self._unset_sibling_line_slots(character_id, keep=voice_line_id)

        return data

    def _unset_sibling_line_slots(self, character_id: str, keep: str) -> None:
        """Mirrors `numeria_forge.voice.pipeline.publish_take`'s own
        auto-unpublish-siblings behavior, one level up: selecting a
        VoiceLine as a character's `line_slot` unselects any other
        VoiceLine of that same character that was previously the
        slot, so at most one is ever selected -- the same
        one-qualifying-record convention `VoiceValidator`'s
        ambiguous-slot check exists to catch if it's ever violated."""

        changed = False

        for entity in graph_service.get_entities():
            if entity.type != "VoiceLine" or entity.id == keep:
                continue

            if (entity.data.get("character") or {}).get("id") != character_id:
                continue

            if not entity.data.get("line_slot"):
                continue

            sibling_path = repository_root() / entity.path
            sibling_data = load_yaml_mapping(sibling_path)
            sibling_data["line_slot"] = False
            sibling_path.write_text(_dump(sibling_data), encoding="utf-8")
            changed = True

        if changed:
            graph_service.refresh()

    def get_voice_line_detail(self, voice_line_id: str) -> VoiceLineDetail:
        entity = graph_service.get_entity(voice_line_id)

        if entity is None or entity.type != "VoiceLine":
            raise VoiceLineNotFoundError(
                f"No VoiceLine found with id '{voice_line_id}'."
            )

        takes = voice_pipeline.list_takes(
            knowledge_root=self._knowledge_root(),
            voice_line_id=voice_line_id,
        )

        take_summaries = [
            VoiceTakeSummary(
                id=take.id,
                name=take.get("name") or take.id,
                approval_status=take.get("approval_status") or "draft",
                published=bool(take.get("published")),
                audio=take.get("audio") or {},
                validation=take.get("validation") or {},
                generation=take.get("generation") or {},
                notes=take.get("notes") or "",
            )
            for take in takes
        ]

        published_take_id = next(
            (take.id for take in take_summaries if take.published), None
        )

        return VoiceLineDetail(
            id=entity.id,
            name=entity.name,
            character_id=(entity.data.get("character") or {}).get("id"),
            approval_status=entity.data.get("approval_status") or "draft",
            line_slot=bool(entity.data.get("line_slot")),
            script=entity.data.get("script") or "",
            fallback_text=entity.data.get("fallback_text") or "",
            provenance=entity.data.get("provenance") or {},
            supersedes=entity.data.get("supersedes"),
            audio_path=entity.data.get("audio_path") or "",
            notes=entity.data.get("notes") or "",
            takes=take_summaries,
            published_take_id=published_take_id,
        )

    # ------------------------------------------- generate/review/publish

    def generate_audio(self, voice_line_id: str) -> GenerateAudioResponse:
        self._voice_line_entity_path(voice_line_id)  # existence check

        try:
            result = voice_pipeline.generate_take(
                knowledge_root=self._knowledge_root(),
                voice_line_id=voice_line_id,
                provider=LocalToneSynthesizerProvider(),
            )
        except voice_pipeline.VoicePipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return GenerateAudioResponse(
            take_id=result.take_id,
            audio_path=str(result.audio_path.relative_to(repository_root())),
            duration_seconds=result.duration_seconds,
            validation_passed=result.validation.passed,
            validation_reasons=list(result.validation.reasons),
        )

    def approve_take(self, take_id: str) -> TakeActionResponse:
        try:
            take = voice_pipeline.approve_take(
                knowledge_root=self._knowledge_root(), take_id=take_id
            )
        except voice_pipeline.VoicePipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return TakeActionResponse(
            id=take.id,
            approval_status=take.get("approval_status") or "draft",
            published=bool(take.get("published")),
            message=f"Take {take.id} approved.",
        )

    def reject_take(self, take_id: str, reason: str) -> TakeActionResponse:
        try:
            take = voice_pipeline.reject_take(
                knowledge_root=self._knowledge_root(),
                take_id=take_id,
                reason=reason,
            )
        except voice_pipeline.VoicePipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return TakeActionResponse(
            id=take.id,
            approval_status=take.get("approval_status") or "draft",
            published=bool(take.get("published")),
            message=f"Take {take.id} rejected.",
        )

    def publish_take(self, take_id: str) -> TakeActionResponse:
        try:
            take = voice_pipeline.publish_take(
                knowledge_root=self._knowledge_root(), take_id=take_id
            )
        except voice_pipeline.VoicePipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return TakeActionResponse(
            id=take.id,
            approval_status=take.get("approval_status") or "draft",
            published=bool(take.get("published")),
            message=f"Take {take.id} published.",
        )


voice_authoring_service = VoiceAuthoringService()
