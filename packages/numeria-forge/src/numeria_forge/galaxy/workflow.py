"""The Galaxy Approval & Publishing Workflow (v3.1.0 -- "Task 2:
Galaxy Canon System"). Per the PRD, "Each galaxy supports: Draft,
Approved, Published, Revision -- using the same governance model
employed by other Canon entities."

Every existing Bible-pattern type in this codebase (`CompositionBible`,
`StyleBible`, `CharacterAppearance`, `CharacterDna`) uses a two-status
DRAFT -> CANON governance model, with "CANON" meaning "approved and
live" in one step. The PRD spells out three distinct governed
statuses for Galaxy (Draft, Approved, Published) rather than two, so
this module gives Galaxy its own three-status lifecycle -- DRAFT ->
APPROVED -> PUBLISHED -- instead of collapsing Approved and Published
into one status the way the two-status types do. "Revision" is not a
fourth status value; per the same "Revision" pattern
`numeria_forge.appearance.workflow.create_revision()` already
established, it's the action of creating a brand-new DRAFT record
seeded from an already-PUBLISHED one, leaving the PUBLISHED original
untouched and still live.

Four entry points, mirroring `numeria_forge.appearance.workflow`'s own
shape:

    `validate_for_approval()` -- read-only. The diagnostics Approve
    blocks on.

    `approve_galaxy()` -- DRAFT -> APPROVED. Hard-gated on
    `validate_for_approval()` passing first.

    `publish_galaxy()` -- APPROVED -> PUBLISHED. The only way a
    Galaxy ever becomes visible to `resolve_galaxy()`'s published-only
    contract.

    `create_revision()` -- the only way an already-PUBLISHED Galaxy is
    ever edited: writes a brand-new DRAFT Galaxy seeded from every
    governed field the PUBLISHED original carries, with
    `previous_revision_id` pointing back at it. The original is left
    completely untouched -- still PUBLISHED, still resolvable --
    until/unless the new revision is itself approved and published.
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

COLLECTION = "galaxies"

#: Governed fields carried forward verbatim from a PUBLISHED original
#: into a new DRAFT `create_revision()` seed -- every field
#: `resolve_galaxy()`/`GalaxyValidator` read, minus `slug` (a galaxy's
#: slug is its stable identity and is never re-assigned by a
#: revision -- the revision is still the *same* galaxy, mid-edit).
_CARRIED_FIELDS: tuple[str, ...] = (
    "slug",
    "name",
    "display_name",
    "description",
    "branch",
    "visual_identity",
    "camera_anchor",
    "default_zoom",
    "created",
    "constellations",
    "future_expansion",
)

DRAFT = "DRAFT"
APPROVED = "APPROVED"
PUBLISHED = "PUBLISHED"


class GalaxyWorkflowError(Exception):
    """Raised by every function in this module on a workflow
    violation -- wrong starting status, failed approval validation."""

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


NOT_DRAFT_CODE = "galaxy.not-draft"
NOT_APPROVED_CODE = "galaxy.not-approved"
NOT_PUBLISHED_CODE = "galaxy.not-published"
APPROVAL_VALIDATION_FAILED_CODE = "galaxy.approval-validation-failed"


@dataclass(frozen=True)
class ApprovalDiagnostic:
    """One reason `validate_for_approval()` would block Approve."""

    code: str
    message: str


def _load_canon(knowledge_root: Path) -> Canon:
    return CanonLoader().load(knowledge_root)


def _find_galaxy(canon: Canon, galaxy_id: str) -> CanonEntity:
    for entity in canon.by_type("Galaxy"):
        if entity.id == galaxy_id:
            return entity
    raise GalaxyWorkflowError(f"No Galaxy found with id '{galaxy_id}'")


def _entity_path(knowledge_root: Path, entity: CanonEntity) -> Path:
    del knowledge_root  # `source_path` is already absolute.
    return entity.source_path


def _write_data(path: Path, data: dict[str, Any]) -> None:
    update_record_file(
        path,
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88),
        canon_id=data.get("id"),
    )


def validate_for_approval(data: dict[str, Any]) -> tuple[ApprovalDiagnostic, ...]:
    """Read-only. The exact diagnostics `approve_galaxy()` blocks on:
    a missing/empty governed field, or a `visual_identity`/
    `camera_anchor` block missing its own required sub-fields."""

    diagnostics: list[ApprovalDiagnostic] = []

    for field in ("slug", "name", "display_name", "description", "branch"):
        if not str(data.get(field) or "").strip():
            diagnostics.append(
                ApprovalDiagnostic(
                    code=f"galaxy.missing-{field.replace('_', '-')}",
                    message=f"Galaxy is missing required field '{field}'.",
                )
            )

    visual = data.get("visual_identity")
    if not isinstance(visual, dict) or not str(visual.get("primary_color") or "").strip():
        diagnostics.append(
            ApprovalDiagnostic(
                code="galaxy.missing-primary-color",
                message="Galaxy is missing visual_identity.primary_color.",
            )
        )
    if not isinstance(visual, dict) or not str(visual.get("secondary_color") or "").strip():
        diagnostics.append(
            ApprovalDiagnostic(
                code="galaxy.missing-secondary-color",
                message="Galaxy is missing visual_identity.secondary_color.",
            )
        )

    anchor = data.get("camera_anchor")
    if not isinstance(anchor, dict) or "x" not in anchor or "y" not in anchor:
        diagnostics.append(
            ApprovalDiagnostic(
                code="galaxy.missing-camera-anchor",
                message="Galaxy is missing camera_anchor.x/camera_anchor.y.",
            )
        )

    return tuple(diagnostics)


def approve_galaxy(*, knowledge_root: Path, galaxy_id: str) -> CanonEntity:
    """DRAFT -> APPROVED. Raises `GalaxyWorkflowError` if the Galaxy
    isn't currently DRAFT, or if `validate_for_approval()` finds any
    blocking diagnostic."""

    canon = _load_canon(knowledge_root)
    entity = _find_galaxy(canon, galaxy_id)

    if entity.data.get("status") != DRAFT:
        raise GalaxyWorkflowError(
            f"Galaxy '{galaxy_id}' is not DRAFT (current status: "
            f"{entity.data.get('status')!r}) -- only a DRAFT Galaxy can be approved.",
            code=NOT_DRAFT_CODE,
        )

    diagnostics = validate_for_approval(entity.data)
    if diagnostics:
        joined = "; ".join(d.message for d in diagnostics)
        raise GalaxyWorkflowError(
            f"Galaxy '{galaxy_id}' failed approval validation: {joined}",
            code=APPROVAL_VALIDATION_FAILED_CODE,
        )

    path = _entity_path(knowledge_root, entity)
    data = dict(entity.data)
    data["status"] = APPROVED
    _write_data(path, data)

    return _find_galaxy(_load_canon(knowledge_root), galaxy_id)


def publish_galaxy(*, knowledge_root: Path, galaxy_id: str) -> CanonEntity:
    """APPROVED -> PUBLISHED. Raises `GalaxyWorkflowError` if the
    Galaxy isn't currently APPROVED."""

    canon = _load_canon(knowledge_root)
    entity = _find_galaxy(canon, galaxy_id)

    if entity.data.get("status") != APPROVED:
        raise GalaxyWorkflowError(
            f"Galaxy '{galaxy_id}' is not APPROVED (current status: "
            f"{entity.data.get('status')!r}) -- only an APPROVED Galaxy can be published.",
            code=NOT_APPROVED_CODE,
        )

    path = _entity_path(knowledge_root, entity)
    data = dict(entity.data)
    data["status"] = PUBLISHED
    _write_data(path, data)

    return _find_galaxy(_load_canon(knowledge_root), galaxy_id)


def create_revision(*, knowledge_root: Path, galaxy_id: str) -> CanonEntity:
    """The only way an already-PUBLISHED Galaxy is ever edited: writes
    a brand-new DRAFT Galaxy seeded from every governed field the
    PUBLISHED original carries, `previous_revision_id` pointing back
    at it. Raises `GalaxyWorkflowError` if the source Galaxy isn't
    currently PUBLISHED."""

    canon = _load_canon(knowledge_root)
    entity = _find_galaxy(canon, galaxy_id)

    if entity.data.get("status") != PUBLISHED:
        raise GalaxyWorkflowError(
            f"Galaxy '{galaxy_id}' is not PUBLISHED (current status: "
            f"{entity.data.get('status')!r}) -- only a PUBLISHED Galaxy can be revised.",
            code=NOT_PUBLISHED_CODE,
        )

    with open_canon_write(knowledge_root):
        new_id = next_entity_id(knowledge_root, "Galaxy")
        slug = str(entity.data.get("slug") or "")
        seeded: dict[str, Any] = {
            "id": new_id,
            "name": entity.data.get("name"),
            "type": "Galaxy",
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

    return _find_galaxy(_load_canon(knowledge_root), new_id)
