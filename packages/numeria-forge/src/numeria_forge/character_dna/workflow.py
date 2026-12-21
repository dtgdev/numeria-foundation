"""The Character DNA Approval & Revision Workflow (v2.7.0 --
"Character DNA Studio", Task 1/Task 2). Character DNA is Canon: a
`CharacterDna` record must be explicitly approved (DRAFT -> CANON)
before `resolve_character_dna()` will resolve it for any downstream
pipeline. Mirrors `numeria_forge.appearance.workflow`'s own
Draft -> Approve -> CANON shape, with one deliberate structural
difference the PRD itself asks for: an Appearance Bible is fully
immutable once CANON (any edit needs `create_revision()`); a
`CharacterDna` is only *partially* locked once CANON -- the ten
Task-2 `identity_lock.LOCKED_FIELDS` need a revision, but every other
field ("Mutable Fields": biography, motivation, speech style,
favorite quote, accessories, current outfit, hair length, facial
expression, and all of Clothing Identity) stays editable in place, no
revision required. See `CharacterDnaCanonImmutableError` below for
where that distinction is actually enforced (in the Studio service
layer's `update_character_dna()`, not here -- this module only ever
handles the DRAFT -> CANON transition and the revision-creation path,
the same "authoring stays a thin CRUD layer, this module owns only
the workflow transitions" split `appearance.workflow` already draws).

Deliberately simplified from `appearance.workflow` in one place: the
PRD's own trigger for locking ("once a character has approved artwork
or published stories") would mean cross-referencing ArtworkTake/Book
publish state from this module, which no other workflow module in
this codebase does. Locking instead fires off this DNA record's own
CANON status -- exactly the same "the record's own publish action is
what locks it" scoping `appearance.identity_lock`'s own hard
enforcement point (`artwork.pipeline.publish_take()`) uses for
Appearance. Declined, documented in
docs/architecture/CHARACTER_DNA.md.
"""

from __future__ import annotations

from numeria_forge.attribution import mark

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from numeria_forge.character_dna.vocabulary import REQUIRED_GOVERNED_FIELDS
from numeria_forge.commands._workspace_shared import next_entity_id, slugify, write_entity
from numeria_forge.integrity import open_canon_write, update_record_file
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.domain.canon.loader import CanonLoader

COLLECTION = "character-dna"

_CARRIED_BLOCKS: tuple[str, ...] = ("identity", "biology", "appearance", "clothing", "personality")


class DnaWorkflowError(Exception):
    """Raised by every function in this module on a workflow
    violation -- wrong starting status, failed approval validation.
    Carries an optional `.code` (dotted, `dna.<problem>`), mirroring
    `appearance.workflow.AppearanceWorkflowError`."""

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


NOT_DRAFT_CODE = "dna.not-draft"
NOT_CANON_CODE = "dna.not-canon"
APPROVAL_VALIDATION_FAILED_CODE = "dna.approval-validation-failed"


@dataclass(frozen=True)
class ApprovalDiagnostic:
    """One reason `validate_for_approval()` would block Approve --
    mirrors `appearance.workflow.ApprovalDiagnostic`."""

    code: str
    message: str


@dataclass(frozen=True)
class DefaultConflict:
    """Mirrors `appearance.workflow.DefaultConflict` -- the
    Character's other current CANON default DNA record, when
    approving this one would need a replace-default decision."""

    existing_default_id: str
    existing_default_name: str


def _load_canon(knowledge_root: Path) -> Canon:
    return CanonLoader().load(knowledge_root)


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _character_id_of(data: dict[str, Any]) -> str:
    character = data.get("character")
    return str(character.get("id") or "").strip() if isinstance(character, dict) else ""


def _canon_dna_for_character(canon: Canon, character_id: str) -> tuple[CanonEntity, ...]:
    return tuple(
        entity
        for entity in canon.by_type("CharacterDna")
        if entity.get("status") == "CANON" and _character_id_of(entity.data) == character_id
    )


def existing_default_conflict(dna_id: str, *, canon: Canon) -> DefaultConflict | None:
    entity = canon.entities.get(dna_id)
    if entity is None or entity.type != "CharacterDna":
        return None
    character_id = _character_id_of(entity.data)
    if not character_id:
        return None
    previous_revision_id = str(entity.data.get("previous_revision_id") or "").strip()
    for sibling in _canon_dna_for_character(canon, character_id):
        if sibling.get("is_default") is True and sibling.id != previous_revision_id:
            return DefaultConflict(
                existing_default_id=sibling.id,
                existing_default_name=str(sibling.get("name") or sibling.id),
            )
    return None


def _flat_get(data: dict, dotted: str) -> str:
    block_name, field_name = dotted.split(".", 1)
    block = data.get(block_name)
    block = block if isinstance(block, dict) else {}
    return str(block.get(field_name) or "").strip()


def validate_for_approval(dna_id: str, *, canon: Canon) -> tuple[ApprovalDiagnostic, ...]:
    """Every reason Approve would refuse this `CharacterDna` -- empty
    iff it's clear to approve. Read-only, mirrors `appearance.workflow.
    validate_for_approval()`."""

    entity = canon.entities.get(dna_id)
    if entity is None or entity.type != "CharacterDna":
        return (
            ApprovalDiagnostic(
                code="dna.not-found", message=f"No CharacterDna found with id '{dna_id}'."
            ),
        )

    data = entity.data
    diagnostics: list[ApprovalDiagnostic] = []

    character_id = _character_id_of(data)
    if not character_id or canon.entities.get(character_id) is None:
        diagnostics.append(
            ApprovalDiagnostic(
                code="dna.no-character",
                message=(
                    "This Character DNA isn't assigned to a real Character -- "
                    "every DNA record must belong to exactly one Character "
                    "before it can be approved."
                ),
            )
        )

    for field_name in REQUIRED_GOVERNED_FIELDS:
        if field_name == "character":
            continue
        block_name = "identity" if field_name not in ("species", "gender", "ethnicity", "age_category") else "biology"
        if not _flat_get(data, f"{block_name}.{field_name}"):
            diagnostics.append(
                ApprovalDiagnostic(
                    code="dna.missing-governed-field",
                    message=(
                        f"`{block_name}.{field_name}` is required and currently "
                        "empty -- every governed field must be filled in before "
                        "approval."
                    ),
                )
            )

    return tuple(diagnostics)


def approve_dna(
    *,
    knowledge_root: Path,
    dna_id: str,
    approved_by: str,
    change_summary: str | None = None,
    make_default: bool | None = None,
) -> CanonEntity:
    """Approve a DRAFT `CharacterDna`: validates first, transitions
    `status` DRAFT -> CANON, writes an `approval` audit block and a
    `revision_history` entry, resolves default-DNA designation --
    mirrors `appearance.workflow.approve_appearance()`'s own
    reasoning field-for-field (including its `make_default` tri-state
    contract)."""

    canon = _load_canon(knowledge_root)
    entity = canon.entities.get(dna_id)

    if entity is None or entity.type != "CharacterDna":
        raise DnaWorkflowError(f"No CharacterDna found with id '{dna_id}'.", code="dna.not-found")

    if entity.get("status") != "DRAFT":
        raise DnaWorkflowError(
            f"CharacterDna '{dna_id}' has status {entity.get('status')!r}, not "
            "'DRAFT' -- only a Draft DNA record can be approved. To change an "
            "already-published locked field, create a revision first.",
            code=NOT_DRAFT_CODE,
        )

    diagnostics = validate_for_approval(dna_id, canon=canon)
    if diagnostics:
        raise DnaWorkflowError(
            "Cannot approve -- " + " ".join(d.message for d in diagnostics),
            code=APPROVAL_VALIDATION_FAILED_CODE,
        )

    character_id = _character_id_of(entity.data)
    previous_revision_id = str(entity.data.get("previous_revision_id") or "").strip()
    previous_entity = canon.entities.get(previous_revision_id) if previous_revision_id else None

    existing_canon = _canon_dna_for_character(canon, character_id)
    if make_default is None:
        make_default = bool(
            (previous_entity is not None and previous_entity.get("is_default") is True)
            or not existing_canon
        )

    data = dict(entity.data)
    data["status"] = "CANON"
    data["is_default"] = make_default
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    governance = dict(data.get("governance") or {})
    governance["approved_by"] = approved_by
    governance["approved_at"] = now
    governance["revision"] = int(data.get("revision") or 1)
    governance["change_summary"] = change_summary or ""
    mark(governance, "approved_by")  # A7
    data["governance"] = governance

    history = list(data.get("revision_history") or [])
    history.append(
        {
            "revision": governance["revision"],
            "event": "DNA Approved" if governance["revision"] == 1 else "Revision Approved",
            "at": now,
            "by": approved_by,
            "reason": change_summary or "",
        }
    )
    mark(history[-1], "by")  # A7
    data["revision_history"] = history

    update_record_file(entity.source_path, _dump(data), canon_id=entity.id)

    if make_default:
        for sibling in existing_canon:
            if sibling.id != dna_id and sibling.get("is_default") is True:
                sibling_data = dict(sibling.data)
                sibling_data["is_default"] = False
                update_record_file(sibling.source_path, _dump(sibling_data), canon_id=sibling.id)

    refreshed_canon = _load_canon(knowledge_root)
    refreshed = refreshed_canon.entities.get(dna_id)
    if refreshed is None:
        raise DnaWorkflowError(f"CharacterDna '{dna_id}' vanished after being approved.")
    return refreshed


def create_revision(
    *, knowledge_root: Path, dna_id: str, reason: str | None = None, approved_by: str | None = None
) -> CanonEntity:
    """The only way to change a locked field on an already-published
    `CharacterDna` (Task 2's "DNA Revision" workflow): writes a
    brand-new `CharacterDna` entity seeded from every block the CANON
    original carries, `status: DRAFT`, `previous_revision_id`
    pointing back at it. The original is never touched -- still
    CANON, still resolvable, until/unless the new revision is itself
    approved. Mutable-field-only edits never need this at all (see
    the Studio service layer's `update_character_dna()`, which writes
    those in place on the CANON record directly)."""

    canon = _load_canon(knowledge_root)
    original = canon.entities.get(dna_id)

    if original is None or original.type != "CharacterDna":
        raise DnaWorkflowError(f"No CharacterDna found with id '{dna_id}'.", code="dna.not-found")

    if original.get("status") != "CANON":
        raise DnaWorkflowError(
            f"CharacterDna '{dna_id}' has status {original.get('status')!r}, not "
            "'CANON' -- only a published DNA record can be revised. Edit the "
            "Draft directly instead.",
            code=NOT_CANON_CODE,
        )

    with open_canon_write(knowledge_root):
        new_entity_id = next_entity_id(knowledge_root, "CharacterDna")
        name = str(original.get("name") or new_entity_id)
        new_revision = int(original.data.get("revision") or 1) + 1
        slug = slugify(f"{name}-revision-{new_revision}")

        new_data: dict[str, Any] = {
            "id": new_entity_id,
            "name": name,
            "type": "CharacterDna",
            "status": "DRAFT",
            "version": "1.0.0",
            "slug": slug,
            "character": {"id": _character_id_of(original.data)},
            "revision": new_revision,
            "previous_revision_id": original.id,
        }
        for block_name in _CARRIED_BLOCKS:
            if isinstance(original.data.get(block_name), dict):
                new_data[block_name] = dict(original.data[block_name])

        history = list(original.data.get("revision_history") or [])
        history.append(
            {
                "revision": new_revision,
                "event": f"Revision {new_revision}",
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "by": approved_by or "",
                "reason": reason or "",
            }
        )
        mark(history[-1], "by")  # A7
        new_data["revision_history"] = history

        write_entity(
            knowledge_root,
            collection=COLLECTION,
            entity_id=new_entity_id,
            slug=slug,
            yaml_body=_dump(new_data),
        )

    refreshed_canon = _load_canon(knowledge_root)
    refreshed = refreshed_canon.entities.get(new_entity_id)
    if refreshed is None:
        raise DnaWorkflowError(f"CharacterDna '{new_entity_id}' vanished after being created.")
    return refreshed


def revision_history(dna_id: str, *, canon: Canon) -> tuple[CanonEntity, ...]:
    """Every revision in this `CharacterDna`'s chain, oldest first --
    mirrors `appearance.workflow.revision_history()` exactly (walk
    `previous_revision_id` backward to the root, then forward to any
    newer revisions)."""

    entity = canon.entities.get(dna_id)
    if entity is None or entity.type != "CharacterDna":
        return ()

    by_id = {e.id: e for e in canon.by_type("CharacterDna")}
    chain: list[CanonEntity] = [entity]

    cursor = entity
    while True:
        previous_id = str(cursor.data.get("previous_revision_id") or "").strip()
        previous = by_id.get(previous_id) if previous_id else None
        if previous is None:
            break
        chain.insert(0, previous)
        cursor = previous

    known_ids = {e.id for e in chain}
    changed = True
    while changed:
        changed = False
        for candidate in by_id.values():
            if candidate.id in known_ids:
                continue
            previous_id = str(candidate.data.get("previous_revision_id") or "").strip()
            if previous_id in known_ids:
                chain.append(candidate)
                known_ids.add(candidate.id)
                changed = True

    chain.sort(key=lambda e: int(e.data.get("revision") or 1))
    return tuple(chain)
