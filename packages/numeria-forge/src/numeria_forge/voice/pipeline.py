"""The actual production step v0.64.0 ("Voice Generation Pipeline")
adds on top of v0.61.0's Voice Canon foundation:

    VoiceLine -> generate audio -> save candidate -> review
              -> approve -> publish

Every stage here is an explicit, individually-invoked function -- no
"generate everything" batch entry point exists, matching the user's
own instruction ("Keep generation explicit and reviewable. Do not
generate every line automatically."). Each function does one real,
disk-visible thing: `generate_take()` writes a new `VoiceTake` entity
(and its `HAS_VOICE_TAKE` relationship) plus a real audio file;
`approve_take()`/`reject_take()` flip `approval_status` in place;
`publish_take()` flips `published` (after checking `approval_status`
first). Nothing here mutates a `VoiceLine` record itself -- the
"Live Audio" a `VoiceLine` shows is resolved at compile time
(`generate_missing_assets.py`) by finding whichever of its takes has
`published: true`, the same read-time-resolution shape Artwork's
`portrait_slot` and VoiceLine's own `line_slot` already established
rather than a copy-up/promotion step.
"""

from __future__ import annotations

import contextlib

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from numeria_forge.integrity import open_canon_write, reserve_ids, update_record_file
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.voice.providers.base import VoiceProvider
from numeria_forge.voice.validation import ValidationResult, validate_audio
from numeria_forge.character_dna import find_dna_for_character, resolve_character_dna
from numeria_forge.character_dna.defaults import resolve_voice_defaults_from_dna
from numeria_forge.scene_plan import (
    ScenePlanResolutionError,
    resolve_scene_plan,
)

TAKE_ID_PREFIX = "NUM-TAKE"
TAKE_DIRECTORY_NAME = "voice-takes"
RELATIONSHIP_ID_PREFIX = "NUM-REL"
RELATIONSHIP_TYPE = "HAS_VOICE_TAKE"


class VoicePipelineError(Exception):
    """Raised for any pipeline precondition failure: an unknown
    VoiceLine id, an attempt to approve/publish a take that hasn't
    earned it, or a take id that doesn't resolve. Kept as one plain
    exception type (rather than a hierarchy) since every call site in
    the CLI handles this the same way: print the message, exit
    non-zero."""


@dataclass(frozen=True)
class GenerateResult:
    take_id: str
    take_directory: Path
    audio_path: Path
    validation: ValidationResult
    duration_seconds: float


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "take"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_canon(knowledge_root: Path) -> Canon:
    return CanonLoader().load(knowledge_root)


def _existing_takes_for_line(canon: Canon, voice_line_id: str) -> tuple[CanonEntity, ...]:
    takes = []

    for entity in canon.by_type("VoiceTake"):
        pointer = entity.get("voice_line") or {}
        if isinstance(pointer, dict) and pointer.get("id") == voice_line_id:
            takes.append(entity)

    return tuple(sorted(takes, key=lambda take: take.id))


def _next_take_id(canon: Canon) -> str:
    highest = 0

    for entity in canon.by_type("VoiceTake"):
        match = re.match(rf"^{TAKE_ID_PREFIX}-(\d+)$", entity.id)
        if match:
            highest = max(highest, int(match.group(1)))

    return f"{TAKE_ID_PREFIX}-{highest + 1:06d}"


def _next_relationship_id(canon: Canon) -> str:
    highest = 0

    for entity in canon.relationships():
        match = re.match(rf"^{RELATIONSHIP_ID_PREFIX}-(\d+)$", entity.id)
        if match:
            highest = max(highest, int(match.group(1)))

    return f"{RELATIONSHIP_ID_PREFIX}-{highest + 1:06d}"


def _take_directory(knowledge_root: Path, take_id: str, slug: str) -> Path:
    take_number = take_id.rsplit("-", 1)[-1]
    return knowledge_root / TAKE_DIRECTORY_NAME / f"{TAKE_ID_PREFIX}-{take_number}-{slug}"


@contextlib.contextmanager
def _take_write(knowledge_root: Path, audio_path: Path, audio_bytes: bytes):
    """A6: one CanonWrite for a take's audio and its records."""

    with open_canon_write(knowledge_root) as canon_write:
        canon_write.write_media(audio_path, audio_bytes)
        yield canon_write


def _read_take(canon: Canon, take_id: str) -> CanonEntity:
    take = canon.entities.get(take_id)

    if take is None or take.type != "VoiceTake":
        raise VoicePipelineError(f"no VoiceTake found with id '{take_id}'")

    return take


def _take_name(voice_line: CanonEntity, take_id: str, attempt_number: int) -> str:
    line_name = voice_line.get("name") or voice_line.id
    take_number = take_id.rsplit("-", 1)[-1]
    return f"{line_name} -- Take {take_number} (attempt {attempt_number})"


def _render_take_entity_yaml(data: dict) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _render_relationship_yaml(
    *, relationship_id: str, voice_line: CanonEntity, take_id: str, take_name: str
) -> str:
    data = {
        "id": relationship_id,
        "type": RELATIONSHIP_TYPE,
        "status": "CANON",
        "version": "1.0.0",
        "source": {
            "id": voice_line.id,
            "type": "VoiceLine",
            "name": voice_line.get("name") or voice_line.id,
        },
        "target": {
            "id": take_id,
            "type": "VoiceTake",
            "name": take_name,
        },
        "description": f"A generated audio take for {voice_line.get('name') or voice_line.id}.",
    }

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def generate_take(
    *,
    knowledge_root: Path,
    voice_line_id: str,
    provider: VoiceProvider,
    voice_params: dict | None = None,
    scene_plan_id: str | None = None,
) -> GenerateResult:
    """Generate one new `VoiceTake` for `voice_line_id`: synthesize
    audio via `provider`, validate it, and write both a new
    `VoiceTake` entity and its `HAS_VOICE_TAKE` relationship to disk.
    Always creates a brand-new take (never overwrites a prior one) --
    "retry/regenerate" is simply calling this again, so a VoiceLine's
    take history is a real, inspectable audit trail rather than a
    single mutable slot.

    `scene_plan_id` (v1.6.0 -- "Scene Planning Foundation") is
    optional and never auto-discovered -- a VoiceLine has no Book/
    Scene relationship of its own to resolve one from, so a caller
    (the CLI or Studio action already producing audio *for* a
    specific ScenePlan) must supply it explicitly. Omitted (every call
    site before this release, and every call site after it that
    doesn't pass one), this take's `generation:` block gains no
    `scene_plan_*`/`book_id` keys at all -- byte-for-byte the same
    shape it always was."""

    voice_params = dict(voice_params or {})
    canon = _load_canon(knowledge_root)

    scene_plan = None
    if scene_plan_id is not None:
        try:
            scene_plan = resolve_scene_plan(scene_plan_id, canon=canon)
        except ScenePlanResolutionError as error:
            raise VoicePipelineError(str(error)) from error

    voice_line = canon.entities.get(voice_line_id)
    if voice_line is None or voice_line.type != "VoiceLine":
        raise VoicePipelineError(f"no VoiceLine found with id '{voice_line_id}'")

    script = voice_line.get("script") or voice_line.get("fallback_text") or ""
    if not str(script).strip():
        raise VoicePipelineError(
            f"VoiceLine '{voice_line_id}' has no script or fallback_text to synthesize"
        )

    # v2.7.0 -- "Character DNA Studio", Task 3 -- "Voice Studio"
    # default set. Best-effort, defensive-only: a VoiceLine with no
    # `character` pointer, or a Character with no CANON DNA record
    # authored yet, simply contributes no defaults -- byte-for-byte
    # the same `voice_params` a caller passed before this release.
    # Defaults are merged in UNDERNEATH whatever the caller already
    # supplied -- an explicit `voice_params` key always wins, so a
    # caller (CLI flag, Studio field) that already asks for a
    # specific gender/energy/etc. is never silently overridden by
    # the Character's own DNA record.
    character_pointer = voice_line.get("character")
    character_id = (
        str(character_pointer.get("id") or "").strip()
        if isinstance(character_pointer, dict)
        else ""
    )
    if character_id:
        try:
            dna_id = find_dna_for_character(character_id, canon=canon)
            if dna_id is not None:
                dna = resolve_character_dna(dna_id, canon=canon)
                for key, value in resolve_voice_defaults_from_dna(dna).items():
                    voice_params.setdefault(key, value)
        except Exception:  # noqa: BLE001 -- defensive, never blocks generation
            pass

    existing_takes = _existing_takes_for_line(canon, voice_line_id)
    attempt_number = len(existing_takes) + 1

    take_id = reserve_ids(knowledge_root, TAKE_ID_PREFIX)[0]
    slug = _slugify(f"{voice_line.get('slug') or voice_line_id}-take-{attempt_number}")
    take_name = _take_name(voice_line, take_id, attempt_number)

    generated = provider.synthesize(str(script).strip(), voice_params)
    validation = validate_audio(
        format=generated.format,
        sample_rate_hz=generated.sample_rate_hz,
        duration_seconds=generated.duration_seconds,
    )

    take_dir = _take_directory(knowledge_root, take_id, slug)
    if take_dir.exists():
        raise VoicePipelineError(
            f"take folder '{take_dir.name}' already exists on disk; refusing to write into it"
        )

    # A6: the audio is written in the same CanonWrite as the take's record
    # (see `_take_write`), so an interrupted or rejected write leaves no
    # audio or take folder behind.
    audio_path = take_dir / f"audio.{generated.format}"

    entity_data = {
        "id": take_id,
        "name": take_name,
        "type": "VoiceTake",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "voice_line": {"id": voice_line_id},
        "approval_status": "draft",
        "published": False,
        "generation": {
            "provider_id": provider.provider_id,
            "provider_version": provider.provider_version,
            "requested_at": _utc_now_iso(),
            "attempt_number": attempt_number,
            "voice_params": voice_params,
        },
        "audio": {
            "path": f"audio.{generated.format}",
            "format": generated.format,
            "sample_rate_hz": generated.sample_rate_hz,
            "channels": generated.channels,
            "duration_seconds": generated.duration_seconds,
        },
        "validation": validation.to_dict(),
        "notes": "",
    }

    # v1.6.0 -- "Scene Planning Foundation". Same conditional-
    # recording rule as `artwork.pipeline.generate_take()`'s own
    # `scene_plan_*`/`book_id` fields: only present when a caller
    # explicitly supplied `scene_plan_id`.
    if scene_plan is not None:
        entity_data["generation"]["scene_plan_id"] = scene_plan.scene_plan_id
        entity_data["generation"]["scene_plan_version"] = scene_plan.version
        entity_data["generation"]["book_id"] = scene_plan.book_id

    with _take_write(knowledge_root, audio_path, generated.audio_bytes) as canon_write:
        canon_write.write_text(take_dir / "entity.yaml",
            _render_take_entity_yaml(entity_data), encoding="utf-8"
        )

        relationship_id = canon_write.allocate(RELATIONSHIP_ID_PREFIX)
        relationship_dir = (
            knowledge_root
            / "relationships"
            / f"{relationship_id}-has_voice_take-{slug}"
        )
        canon_write.write_text(relationship_dir / "entity.yaml",
            _render_relationship_yaml(
                relationship_id=relationship_id,
                voice_line=voice_line,
                take_id=take_id,
                take_name=take_name,
            ),
            encoding="utf-8",
        )

    return GenerateResult(
        take_id=take_id,
        take_directory=take_dir,
        audio_path=audio_path,
        validation=validation,
        duration_seconds=generated.duration_seconds,
    )


def generate_narration_take(
    *,
    knowledge_root: Path,
    voice_line_id: str,
    provider: VoiceProvider,
    voice_params: dict | None = None,
) -> GenerateResult:
    """Generate one new `VoiceTake` for a narration-purposed VoiceLine
    (v0.73.0 -- "Narrated Reel") -- the read-along counterpart to
    `generate_take()` above. Mirrors it exactly except for where the
    script comes from: a narration VoiceLine deliberately carries no
    `script`/`fallback_text` of its own (unlike a character's
    signature-line VoiceLine) -- its script is its linked Narration's
    own `text` field, read fresh at generation time via the VoiceLine's
    embedded `narration: {id: ...}` pointer (the same dual-modeled
    shape `SceneArtwork.scene`/`BookPage.narration` already established
    for this Canon, registered alongside the formal `MAY_HAVE_VOICE_LINE`
    (Narration -> VoiceLine) edge -- see
    docs/architecture/BOOK_COMPOSITION_PIPELINE.md). This keeps the
    narration's prose governed in exactly one place (the `Narration`
    entity) rather than copied onto every VoiceLine that reads it
    aloud.

    Everything downstream of the script is identical to `generate_take()`:
    the resulting `VoiceTake`'s own `voice_line: {id: ...}` pointer and
    `HAS_VOICE_TAKE` relationship are unchanged (a narration VoiceLine
    is still type `VoiceLine`, so `approve_take()`/`reject_take()`/
    `publish_take()`/`list_takes()`/`_existing_takes_for_line()` all
    already work unmodified -- none of them assume anything about
    *why* a VoiceLine needs audio, only that it's a `VoiceLine` with
    takes pointing at it by id)."""

    voice_params = voice_params or {}
    canon = _load_canon(knowledge_root)

    voice_line = canon.entities.get(voice_line_id)
    if voice_line is None or voice_line.type != "VoiceLine":
        raise VoicePipelineError(f"no VoiceLine found with id '{voice_line_id}'")

    narration_id = (voice_line.get("narration") or {}).get("id")
    narration = canon.entities.get(narration_id) if narration_id else None

    if narration is None or narration.type != "Narration":
        raise VoicePipelineError(
            f"VoiceLine '{voice_line_id}' has no resolvable Narration "
            f"(narration.id={narration_id!r}) to read a script from"
        )

    script = str(narration.get("text") or "").strip()
    if not script:
        raise VoicePipelineError(
            f"Narration '{narration_id}' (linked from VoiceLine "
            f"'{voice_line_id}') has no text to synthesize"
        )

    existing_takes = _existing_takes_for_line(canon, voice_line_id)
    attempt_number = len(existing_takes) + 1

    take_id = reserve_ids(knowledge_root, TAKE_ID_PREFIX)[0]
    slug = _slugify(f"{voice_line.get('slug') or voice_line_id}-take-{attempt_number}")
    take_name = _take_name(voice_line, take_id, attempt_number)

    generated = provider.synthesize(script, voice_params)
    validation = validate_audio(
        format=generated.format,
        sample_rate_hz=generated.sample_rate_hz,
        duration_seconds=generated.duration_seconds,
    )

    take_dir = _take_directory(knowledge_root, take_id, slug)
    if take_dir.exists():
        raise VoicePipelineError(
            f"take folder '{take_dir.name}' already exists on disk; refusing to write into it"
        )

    # A6: the audio is written in the same CanonWrite as the take's record
    # (see `_take_write`), so an interrupted or rejected write leaves no
    # audio or take folder behind.
    audio_path = take_dir / f"audio.{generated.format}"

    entity_data = {
        "id": take_id,
        "name": take_name,
        "type": "VoiceTake",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "voice_line": {"id": voice_line_id},
        "approval_status": "draft",
        "published": False,
        "generation": {
            "provider_id": provider.provider_id,
            "provider_version": provider.provider_version,
            "requested_at": _utc_now_iso(),
            "attempt_number": attempt_number,
            "voice_params": voice_params,
        },
        "audio": {
            "path": f"audio.{generated.format}",
            "format": generated.format,
            "sample_rate_hz": generated.sample_rate_hz,
            "channels": generated.channels,
            "duration_seconds": generated.duration_seconds,
        },
        "validation": validation.to_dict(),
        "notes": (
            f"Read-along narration audio for Narration '{narration_id}' "
            "(Narrated Reel, v0.73.0)."
        ),
    }

    with _take_write(knowledge_root, audio_path, generated.audio_bytes) as canon_write:
        canon_write.write_text(take_dir / "entity.yaml",
            _render_take_entity_yaml(entity_data), encoding="utf-8"
        )

        relationship_id = canon_write.allocate(RELATIONSHIP_ID_PREFIX)
        relationship_dir = (
            knowledge_root
            / "relationships"
            / f"{relationship_id}-has_voice_take-{slug}"
        )
        canon_write.write_text(relationship_dir / "entity.yaml",
            _render_relationship_yaml(
                relationship_id=relationship_id,
                voice_line=voice_line,
                take_id=take_id,
                take_name=take_name,
            ),
            encoding="utf-8",
        )

    return GenerateResult(
        take_id=take_id,
        take_directory=take_dir,
        audio_path=audio_path,
        validation=validation,
        duration_seconds=generated.duration_seconds,
    )


def _rewrite_take(knowledge_root: Path, take_id: str, mutate) -> CanonEntity:
    canon = _load_canon(knowledge_root)
    take = _read_take(canon, take_id)

    data = dict(take.data)
    mutate(data)

    take_path = take.source_path
    update_record_file(take_path, _render_take_entity_yaml(data), canon_id=take_id, knowledge_root=knowledge_root)

    # Return the freshly-written state, not the pre-mutation entity that
    # was loaded at the top of this function -- `take` above still holds
    # the old `approval_status`/`published` values in memory even though
    # the file on disk now has the new ones, so every caller (and every
    # CLI command reporting a take's new status back to the user) would
    # silently report stale data without this reload.
    refreshed_canon = _load_canon(knowledge_root)
    return _read_take(refreshed_canon, take_id)


def approve_take(*, knowledge_root: Path, take_id: str) -> CanonEntity:
    """Approve a take -- hard-gated on its own validation having
    passed, so a take that failed duration/format validation can never
    be approved regardless of how review goes."""

    canon = _load_canon(knowledge_root)
    take = _read_take(canon, take_id)

    validation_block = take.get("validation") or {}
    if not validation_block.get("passed"):
        raise VoicePipelineError(
            f"take '{take_id}' failed validation and cannot be approved: "
            f"{', '.join(validation_block.get('reasons', [])) or 'no validation recorded'}"
        )

    def mutate(data: dict) -> None:
        data["approval_status"] = "approved"

    return _rewrite_take(knowledge_root, take_id, mutate)


def reject_take(*, knowledge_root: Path, take_id: str, reason: str = "") -> CanonEntity:
    def mutate(data: dict) -> None:
        data["approval_status"] = "rejected"
        data["published"] = False
        if reason:
            data["notes"] = reason

    return _rewrite_take(knowledge_root, take_id, mutate)


def publish_take(*, knowledge_root: Path, take_id: str) -> CanonEntity:
    """Publish a take as its VoiceLine's live audio -- hard-gated on
    `approval_status == approved` first, and unpublishes every other
    take of the same VoiceLine so at most one take is ever published
    at a time (mirrors Artwork's `portrait_slot` / VoiceLine's
    `line_slot` one-qualifying-record convention)."""

    canon = _load_canon(knowledge_root)
    take = _read_take(canon, take_id)

    if take.get("approval_status") != "approved":
        raise VoicePipelineError(
            f"take '{take_id}' must be approved before it can be published "
            f"(current status: {take.get('approval_status')!r})"
        )

    voice_line_pointer = take.get("voice_line") or {}
    voice_line_id = voice_line_pointer.get("id")

    for sibling in _existing_takes_for_line(canon, voice_line_id):
        if sibling.id != take_id and sibling.get("published"):

            def unpublish(data: dict) -> None:
                data["published"] = False

            _rewrite_take(knowledge_root, sibling.id, unpublish)

    def mutate(data: dict) -> None:
        data["published"] = True

    return _rewrite_take(knowledge_root, take_id, mutate)


def list_takes(*, knowledge_root: Path, voice_line_id: str) -> tuple[CanonEntity, ...]:
    canon = _load_canon(knowledge_root)

    voice_line = canon.entities.get(voice_line_id)
    if voice_line is None or voice_line.type != "VoiceLine":
        raise VoicePipelineError(f"no VoiceLine found with id '{voice_line_id}'")

    return _existing_takes_for_line(canon, voice_line_id)
