"""The Constellation Approval & Publishing Workflow (v3.2.0 -- "Task
3: Constellation Framework"). A Constellation is governed exactly the
way its parent Galaxy is -- three explicit statuses, DRAFT -> APPROVED
-> PUBLISHED, with "Revision" as an action (not a fourth status) that
seeds a brand-new DRAFT from an already-PUBLISHED record. This module
mirrors `numeria_forge.galaxy.workflow`'s own shape field-for-field;
see that module's docstring for the fuller reasoning on why three
statuses rather than the two-status DRAFT/CANON model most other
Bible-pattern types use.

Four entry points, same shape as `numeria_forge.galaxy.workflow`:

    `validate_for_approval()` -- read-only. The diagnostics Approve
    blocks on.

    `approve_constellation()` -- DRAFT -> APPROVED.

    `publish_constellation()` -- APPROVED -> PUBLISHED. The only way a
    Constellation ever becomes visible to `resolve_constellation()`'s
    published-only contract.

    `create_revision()` -- PUBLISHED -> a brand-new DRAFT revision,
    `previous_revision_id` pointing back, original untouched.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from numeria_forge.commands._workspace_shared import next_entity_id, write_entity
from numeria_forge.integrity import open_canon_write, update_record_file
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.domain.canon.loader import CanonLoader

COLLECTION = "constellations"

#: Governed fields carried forward verbatim from a PUBLISHED original
#: into a new DRAFT `create_revision()` seed -- every field
#: `resolve_constellation()`/`ConstellationValidator` read, minus
#: `slug` (never re-assigned by a revision) and `galaxy` (a
#: revision never moves a constellation to a different galaxy --
#: that would be a new constellation, not a revision of this one).
_CARRIED_FIELDS: tuple[str, ...] = (
    "slug",
    "galaxy",
    "name",
    "display_name",
    "description",
    "camera_anchor",
    "created",
    "themes",
)

DRAFT = "DRAFT"
APPROVED = "APPROVED"
PUBLISHED = "PUBLISHED"


class ConstellationWorkflowError(Exception):
    """Raised by every function in this module on a workflow
    violation -- wrong starting status, failed approval validation."""

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


NOT_DRAFT_CODE = "constellation.not-draft"
NOT_APPROVED_CODE = "constellation.not-approved"
NOT_PUBLISHED_CODE = "constellation.not-published"
APPROVAL_VALIDATION_FAILED_CODE = "constellation.approval-validation-failed"


@dataclass(frozen=True)
class ApprovalDiagnostic:
    """One reason `validate_for_approval()` would block Approve."""

    code: str
    message: str


def _load_canon(knowledge_root: Path) -> Canon:
    return CanonLoader().load(knowledge_root)


def _find_constellation(canon: Canon, constellation_id: str) -> CanonEntity:
    for entity in canon.by_type("Constellation"):
        if entity.id == constellation_id:
            return entity
    raise ConstellationWorkflowError(
        f"No Constellation found with id '{constellation_id}'"
    )


def _find_galaxy(canon: Canon, slug: str) -> CanonEntity | None:
    for entity in canon.by_type("Galaxy"):
        if str(entity.data.get("slug") or "") == slug:
            return entity
    return None


def _entity_path(knowledge_root: Path, entity: CanonEntity) -> Path:
    del knowledge_root  # `source_path` is already absolute.
    return entity.source_path


def _write_data(path: Path, data: dict[str, Any]) -> None:
    update_record_file(
        path,
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88),
        canon_id=data.get("id"),
    )


def validate_for_approval(data: dict[str, Any], *, canon: Canon) -> tuple[ApprovalDiagnostic, ...]:
    """Read-only. The exact diagnostics `approve_constellation()`
    blocks on: a missing/empty governed field, a `camera_anchor`
    block missing its own required sub-fields, or a `galaxy` pointer
    that doesn't resolve to any real Galaxy's `slug`."""

    diagnostics: list[ApprovalDiagnostic] = []

    for field in ("slug", "galaxy", "name", "display_name", "description"):
        if not str(data.get(field) or "").strip():
            diagnostics.append(
                ApprovalDiagnostic(
                    code=f"constellation.missing-{field.replace('_', '-')}",
                    message=f"Constellation is missing required field '{field}'.",
                )
            )

    anchor = data.get("camera_anchor")
    if not isinstance(anchor, dict) or "x" not in anchor or "y" not in anchor:
        diagnostics.append(
            ApprovalDiagnostic(
                code="constellation.missing-camera-anchor",
                message="Constellation is missing camera_anchor.x/camera_anchor.y.",
            )
        )

    galaxy_slug = str(data.get("galaxy") or "").strip()
    if galaxy_slug and _find_galaxy(canon, galaxy_slug) is None:
        diagnostics.append(
            ApprovalDiagnostic(
                code="constellation.unknown-galaxy",
                message=f"Constellation's galaxy '{galaxy_slug}' does not match any real Galaxy slug.",
            )
        )

    return tuple(diagnostics)


def approve_constellation(*, knowledge_root: Path, constellation_id: str) -> CanonEntity:
    """DRAFT -> APPROVED. Raises `ConstellationWorkflowError` if the
    Constellation isn't currently DRAFT, or if `validate_for_
    approval()` finds any blocking diagnostic."""

    canon = _load_canon(knowledge_root)
    entity = _find_constellation(canon, constellation_id)

    if entity.data.get("status") != DRAFT:
        raise ConstellationWorkflowError(
            f"Constellation '{constellation_id}' is not DRAFT (current status: "
            f"{entity.data.get('status')!r}) -- only a DRAFT Constellation can be approved.",
            code=NOT_DRAFT_CODE,
        )

    diagnostics = validate_for_approval(entity.data, canon=canon)
    if diagnostics:
        joined = "; ".join(d.message for d in diagnostics)
        raise ConstellationWorkflowError(
            f"Constellation '{constellation_id}' failed approval validation: {joined}",
            code=APPROVAL_VALIDATION_FAILED_CODE,
        )

    path = _entity_path(knowledge_root, entity)
    data = dict(entity.data)
    data["status"] = APPROVED
    _write_data(path, data)

    return _find_constellation(_load_canon(knowledge_root), constellation_id)


def publish_constellation(*, knowledge_root: Path, constellation_id: str) -> CanonEntity:
    """APPROVED -> PUBLISHED. Raises `ConstellationWorkflowError` if
    the Constellation isn't currently APPROVED."""

    canon = _load_canon(knowledge_root)
    entity = _find_constellation(canon, constellation_id)

    if entity.data.get("status") != APPROVED:
        raise ConstellationWorkflowError(
            f"Constellation '{constellation_id}' is not APPROVED (current status: "
            f"{entity.data.get('status')!r}) -- only an APPROVED Constellation can be published.",
            code=NOT_APPROVED_CODE,
        )

    path = _entity_path(knowledge_root, entity)
    data = dict(entity.data)
    data["status"] = PUBLISHED
    _write_data(path, data)

    return _find_constellation(_load_canon(knowledge_root), constellation_id)


def create_revision(*, knowledge_root: Path, constellation_id: str) -> CanonEntity:
    """The only way an already-PUBLISHED Constellation is ever
    edited: writes a brand-new DRAFT Constellation seeded from every
    governed field the PUBLISHED original carries, `previous_
    revision_id` pointing back at it. Raises
    `ConstellationWorkflowError` if the source isn't currently
    PUBLISHED."""

    canon = _load_canon(knowledge_root)
    entity = _find_constellation(canon, constellation_id)

    if entity.data.get("status") != PUBLISHED:
        raise ConstellationWorkflowError(
            f"Constellation '{constellation_id}' is not PUBLISHED (current status: "
            f"{entity.data.get('status')!r}) -- only a PUBLISHED Constellation can be revised.",
            code=NOT_PUBLISHED_CODE,
        )

    with open_canon_write(knowledge_root):
        new_id = next_entity_id(knowledge_root, "Constellation")
        slug = str(entity.data.get("slug") or "")
        seeded: dict[str, Any] = {
            "id": new_id,
            "name": entity.data.get("name"),
            "type": "Constellation",
            "status": DRAFT,
            "version": "1.0.0",
            "previous_revision_id": entity.id,
        }
        for field in _CARRIED_FIELDS:
            if field != "name":
                seeded[field] = entity.data.get(field)

        body = yaml.safe_dump(seeded, sort_keys=False, allow_unicode=True, width=88)
        write_entity(
            knowledge_root,
            collection=COLLECTION,
            entity_id=new_id,
            slug=f"{slug}-revision",
            yaml_body=body,
        )

    return _find_constellation(_load_canon(knowledge_root), new_id)
