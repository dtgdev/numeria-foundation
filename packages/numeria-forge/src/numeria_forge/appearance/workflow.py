"""The Character Appearance Approval & Publishing Workflow (v1.8.0 --
"NUM-APPEAR-001"). An Appearance Bible is part of Numeria Canon and,
per that spec, "must be explicitly reviewed and approved" before it
can govern artwork generation. `resolve_character_appearance()`
(`numeria_forge.appearance.resolver`) already refuses to resolve
anything but a `status: CANON` record -- that half of the contract
predates this module and needed no change. What was missing was the
explicit, auditable *transition* itself: Draft -> Approve -> CANON
(Published), plus what happens to an already-published Appearance
Bible when it needs to change.

Three entry points, each disk-visible and individually invoked --
mirrors `artwork.pipeline.approve_take()`/`publish_take()`'s own
"explicit function per stage, no batch entry point" shape:

    `validate_for_approval()` -- read-only. The exact diagnostics
    Approve blocks on: missing `character`, missing/empty governed
    field, an unrecognized `height` category, and (new here) a
    default-appearance conflict. Exposed separately from
    `approve_appearance()` so a caller (the Studio's own "Approve"
    button) can show these *before* the user even attempts to
    approve, not just as an error after the fact.

    `approve_appearance()` -- the only way a `CharacterAppearance`
    ever moves from DRAFT to CANON. Hard-gated on
    `validate_for_approval()` passing first (AC-3). Writes an
    `approval` audit block (approver, timestamp, revision, optional
    change summary -- AC-8) and decides whether this revision becomes
    its Character's new default (AC-7): automatically, if it's a
    revision of the appearance that already was default, or if it's
    the Character's first-ever CANON appearance; otherwise it stays a
    second, non-default CANON Appearance Bible for that Character.
    When it does become the new default, the CANON predecessor it
    supersedes (if any) has its own `is_default` cleared in the same
    call -- Archived Canon, never deleted, never demoted out of
    `status: CANON` (AC-6/AC-8: "previously approved revisions remain
    immutable... accessible via version history").

    `create_revision()` -- the only way an already-published
    (`status: CANON`) `CharacterAppearance` is ever edited (AC-6): it
    is never mutated in place. This writes a brand-new
    `CharacterAppearance` entity, `status: DRAFT`, seeded from every
    governed field the CANON original carries, with
    `previous_revision_id` pointing back at it. The original is left
    completely untouched -- still CANON, still resolvable, still
    governing generation -- until/unless the new revision is itself
    approved.

Deliberately outside this module's job: authoring the governed fields
themselves (create/update stays `CharacterAppearanceService`'s thin
CRUD layer, unchanged) and the Character Identity Lock Rule
(`appearance.identity_lock`) -- that rule fires at `artwork.pipeline.
publish_take()`, the moment a take actually goes live, a separate and
later concern from *this* Appearance Bible's own Draft/CANON status.
"""

from __future__ import annotations

from numeria_forge.attribution import mark

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from numeria_forge.appearance.vocabulary import (
    REQUIRED_GOVERNED_FIELDS,
    SUPPORTED_HEIGHT_CATEGORIES,
)
from numeria_forge.commands._workspace_shared import next_entity_id, slugify, write_entity
from numeria_forge.integrity import open_canon_write, update_record_file
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.domain.canon.loader import CanonLoader

COLLECTION = "character-appearances"

#: Governed fields carried forward verbatim from a CANON original into
#: the new DRAFT `create_revision()` seeds -- every field
#: `resolve_character_appearance()`/`CharacterAppearanceValidator`
#: read, minus `character` (handled separately below) and
#: `diversity_attributes` (an optional block, copied only if present).
_CARRIED_FIELDS: tuple[str, ...] = (
    "name",
    "hair",
    "eyes",
    "face_shape",
    "build",
    "height",
    "skin_tone",
    "smile",
    "expression_range",
    "accessories",
    "forbidden",
    "description",
)


class AppearanceWorkflowError(Exception):
    """Raised by every function in this module on a workflow
    violation -- wrong starting status, failed approval validation, a
    duplicate-default conflict. Carries an optional `.code` (dotted,
    `appearance.<problem>`) so the Studio API layer can attach
    structured `{code, message}` detail the same way `artwork.
    pipeline.ArtworkPipelineError` already does, rather than every
    caller string-matching the message."""

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


NOT_DRAFT_CODE = "appearance.not-draft"
NOT_CANON_CODE = "appearance.not-canon"
APPROVAL_VALIDATION_FAILED_CODE = "appearance.approval-validation-failed"


@dataclass(frozen=True)
class ApprovalDiagnostic:
    """One reason `validate_for_approval()` would block Approve --
    a `code`/`message` pair, mirroring `numeria_forge.diagnostics.
    Diagnostic`'s own shape closely enough to render identically in
    the Studio, but deliberately not that exact type: these are
    ERROR-level and approval-blocking by construction, never the
    WARNING-level, opt-in governance sweep `CharacterAppearanceValidator`
    runs across the whole Canon independently of any one approval
    attempt."""

    code: str
    message: str


@dataclass(frozen=True)
class DefaultConflict:
    """Returned by `existing_default_conflict()` when a Character
    already has a CANON default Appearance Bible other than the one
    being approved (v1.8.1 -- AC-12: "the user shall be prompted
    whether to make the newly approved Appearance the new default").
    Deliberately *not* an `ApprovalDiagnostic` -- approving without
    overriding the default is a perfectly valid outcome (the approved
    record simply becomes a second, non-default CANON Appearance
    Bible for its Character); this is purely the information a caller
    (the Studio's own Approve panel) needs to decide whether to show
    a replace-default prompt at all."""

    existing_default_id: str
    existing_default_name: str


def _load_canon(knowledge_root: Path) -> Canon:
    return CanonLoader().load(knowledge_root)


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


def _character_id_of(data: dict[str, Any]) -> str:
    character = data.get("character")
    return str(character.get("id") or "").strip() if isinstance(character, dict) else ""


def _canon_appearances_for_character(canon: Canon, character_id: str) -> tuple[CanonEntity, ...]:
    return tuple(
        entity
        for entity in canon.by_type("CharacterAppearance")
        if entity.get("status") == "CANON" and _character_id_of(entity.data) == character_id
    )


def existing_default_conflict(
    appearance_id: str, *, canon: Canon
) -> DefaultConflict | None:
    """`None` iff approving `appearance_id` needs no default decision
    at all -- either its Character has no existing CANON default, or
    the existing default *is* this record's own `previous_revision_id`
    (AC-7's "revising the default supersedes it" rule already applies
    automatically, no prompt needed). Otherwise, the Character's
    current default -- for a caller to render AC-12's replace-default
    prompt against ("Make this the default appearance for
    {character}?")."""

    entity = canon.entities.get(appearance_id)
    if entity is None or entity.type != "CharacterAppearance":
        return None

    character_id = _character_id_of(entity.data)
    if not character_id:
        return None

    previous_revision_id = str(entity.data.get("previous_revision_id") or "").strip()
    for sibling in _canon_appearances_for_character(canon, character_id):
        if sibling.get("is_default") is True and sibling.id != previous_revision_id:
            return DefaultConflict(
                existing_default_id=sibling.id,
                existing_default_name=str(sibling.get("name") or sibling.id),
            )
    return None


def validate_for_approval(
    appearance_id: str, *, canon: Canon
) -> tuple[ApprovalDiagnostic, ...]:
    """Every reason Approve would refuse this `CharacterAppearance` --
    empty iff it's clear to approve. Read-only; never mutates
    anything, never raises for a missing/wrong-type entity (returns a
    single diagnostic instead) so a caller can always safely call this
    first and render the result."""

    entity = canon.entities.get(appearance_id)
    if entity is None or entity.type != "CharacterAppearance":
        return (
            ApprovalDiagnostic(
                code="appearance.not-found",
                message=f"No CharacterAppearance found with id '{appearance_id}'.",
            ),
        )

    data = entity.data
    diagnostics: list[ApprovalDiagnostic] = []

    character_id = _character_id_of(data)
    if not character_id or canon.entities.get(character_id) is None:
        diagnostics.append(
            ApprovalDiagnostic(
                code="appearance.no-character",
                message=(
                    "This Appearance Bible isn't assigned to a real "
                    "Character -- every Appearance Bible must belong to "
                    "exactly one Character before it can be approved."
                ),
            )
        )

    for field_name in REQUIRED_GOVERNED_FIELDS:
        if field_name == "character":
            continue
        if not str(data.get(field_name) or "").strip():
            diagnostics.append(
                ApprovalDiagnostic(
                    code="appearance.missing-governed-field",
                    message=(
                        f"`{field_name}` is required and currently empty -- "
                        "every governed field must be filled in before "
                        "approval."
                    ),
                )
            )

    height = str(data.get("height") or "").strip()
    if height and height not in SUPPORTED_HEIGHT_CATEGORIES:
        diagnostics.append(
            ApprovalDiagnostic(
                code="appearance.invalid-height",
                message=(
                    f"`height: {height!r}` isn't one of the recognized "
                    f"categories ({', '.join(sorted(SUPPORTED_HEIGHT_CATEGORIES))})."
                ),
            )
        )

    #  v1.8.1 -- "Approve & Publish / Replace Default" (AC-12). A
    #  Character already having a different CANON default used to be
    #  an unconditional approval-blocking diagnostic here -- which
    #  meant a Character could never actually gain a second,
    #  alternate CANON Appearance Bible through this workflow at all,
    #  contradicting the spec's own "a Character may have multiple
    #  Appearance Bibles but exactly one Default." That's no longer a
    #  blocking concern: it's surfaced instead as non-blocking
    #  information via `existing_default_conflict()`, for the Studio
    #  to render its replace-default prompt against. Approving here
    #  with `make_default` left `False` (explicitly, or by declining
    #  the prompt) simply leaves this record CANON and non-default,
    #  which is a perfectly valid, intentional outcome.

    return tuple(diagnostics)


def approve_appearance(
    *,
    knowledge_root: Path,
    appearance_id: str,
    approved_by: str,
    change_summary: str | None = None,
    make_default: bool | None = None,
) -> CanonEntity:
    """Approve a DRAFT `CharacterAppearance`: validates first
    (`validate_for_approval()`), then transitions `status` DRAFT ->
    CANON, writes the `approval` audit block, and resolves default-
    appearance designation. Raises `AppearanceWorkflowError` if the
    record isn't a DRAFT `CharacterAppearance` or validation fails.

    `make_default` (v1.8.1 -- "Approve & Publish / Replace Default"):

    - `None` (default, backward compatible with v1.8.0) -- decide
      automatically: `True` if this revision was already its
      Character's default before being revised, or if the Character
      has no existing CANON appearance at all (AC-11: "approving the
      first Appearance Bible shall automatically designate it as the
      Character's default. No additional user action is required.");
      `False` otherwise, leaving this record a second, non-default
      CANON Appearance Bible for its Character.
    - `True`/`False` explicitly -- the caller's own decision (AC-12:
      "the user shall be prompted whether to make the newly approved
      Appearance the new default"), typically after
      `existing_default_conflict()` told it a decision was needed.
      `True` supersedes *any* current CANON default for the
      Character, not only one this record happens to revise --
      clearing every other default in the same call, so the "exactly
      one CANON Appearance Bible per Character may be default"
      invariant never breaks even when the caller overrides the
      automatic choice.
    """

    canon = _load_canon(knowledge_root)
    entity = canon.entities.get(appearance_id)

    if entity is None or entity.type != "CharacterAppearance":
        raise AppearanceWorkflowError(
            f"No CharacterAppearance found with id '{appearance_id}'.",
            code="appearance.not-found",
        )

    if entity.get("status") != "DRAFT":
        raise AppearanceWorkflowError(
            f"CharacterAppearance '{appearance_id}' has status "
            f"{entity.get('status')!r}, not 'DRAFT' -- only a Draft "
            "Appearance Bible can be approved. To change an already-"
            "published one, create a revision first.",
            code=NOT_DRAFT_CODE,
        )

    diagnostics = validate_for_approval(appearance_id, canon=canon)
    if diagnostics:
        raise AppearanceWorkflowError(
            "Cannot approve -- " + " ".join(d.message for d in diagnostics),
            code=APPROVAL_VALIDATION_FAILED_CODE,
        )

    character_id = _character_id_of(entity.data)
    previous_revision_id = str(entity.data.get("previous_revision_id") or "").strip()
    previous_entity = canon.entities.get(previous_revision_id) if previous_revision_id else None

    existing_canon = _canon_appearances_for_character(canon, character_id)
    if make_default is None:
        make_default = bool(
            (previous_entity is not None and previous_entity.get("is_default") is True)
            or not existing_canon
        )

    data = dict(entity.data)
    data["status"] = "CANON"
    data["is_default"] = make_default
    data["approval"] = {
        "approved_by": approved_by,
        "approved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "revision": int(data.get("revision") or 1),
        "change_summary": change_summary or "",
    }
    mark(data["approval"], "approved_by")  # A7
    update_record_file(entity.source_path, _dump(data), canon_id=entity.id)

    if make_default:
        #  Clear `is_default` on every OTHER CANON sibling for this
        #  Character -- not just `previous_entity` -- so an explicit
        #  `make_default=True` override (AC-12) can supersede any
        #  current default, not only one this record happens to
        #  revise. At most one sibling should ever have `is_default:
        #  true` at a time, but loop rather than assume that to stay
        #  correct even against hand-edited Canon.
        for sibling in existing_canon:
            if sibling.id != appearance_id and sibling.get("is_default") is True:
                sibling_data = dict(sibling.data)
                sibling_data["is_default"] = False
                update_record_file(sibling.source_path, _dump(sibling_data), canon_id=sibling.id)

    refreshed_canon = _load_canon(knowledge_root)
    refreshed = refreshed_canon.entities.get(appearance_id)
    if refreshed is None:
        raise AppearanceWorkflowError(
            f"CharacterAppearance '{appearance_id}' vanished after being approved."
        )
    return refreshed


def create_revision(*, knowledge_root: Path, appearance_id: str) -> CanonEntity:
    """The only way to edit an already-published `CharacterAppearance`
    (AC-6): writes a brand-new `CharacterAppearance` entity seeded
    from every governed field the CANON original carries, `status:
    DRAFT`, `previous_revision_id` pointing back at the original.
    Raises `AppearanceWorkflowError` if `appearance_id` isn't a CANON
    `CharacterAppearance`. The original is never touched by this call
    -- still CANON, still resolvable, until/unless the new revision is
    itself approved."""

    canon = _load_canon(knowledge_root)
    original = canon.entities.get(appearance_id)

    if original is None or original.type != "CharacterAppearance":
        raise AppearanceWorkflowError(
            f"No CharacterAppearance found with id '{appearance_id}'.",
            code="appearance.not-found",
        )

    if original.get("status") != "CANON":
        raise AppearanceWorkflowError(
            f"CharacterAppearance '{appearance_id}' has status "
            f"{original.get('status')!r}, not 'CANON' -- only a "
            "published Appearance Bible can be revised. Edit the Draft "
            "directly instead.",
            code=NOT_CANON_CODE,
        )

    with open_canon_write(knowledge_root):
        new_entity_id = next_entity_id(knowledge_root, "CharacterAppearance")
        name = str(original.get("name") or new_entity_id)
        new_revision = int(original.data.get("revision") or 1) + 1
        #  A revision's slug must never collide with the CANON original's own
        #  slug (or any earlier revision's) -- DuplicateSlugValidator treats
        #  that as a hard ERROR, and every revision otherwise shares the same
        #  Character name. Suffix with the revision number, the same
        #  "-take-{n}" disambiguation `artwork.pipeline` already uses to keep
        #  repeated ArtworkTake/VoiceTake slugs for one Character unique.
        slug = slugify(f"{name}-revision-{new_revision}")

        new_data: dict[str, Any] = {
            "id": new_entity_id,
            "name": name,
            "type": "CharacterAppearance",
            "status": "DRAFT",
            "version": "1.0.0",
            "slug": slug,
            "character": {"id": _character_id_of(original.data)},
            "revision": new_revision,
            "previous_revision_id": original.id,
        }
        for field_name in _CARRIED_FIELDS:
            if field_name in ("name",):
                continue
            if field_name in original.data:
                new_data[field_name] = original.data[field_name]
        if isinstance(original.data.get("diversity_attributes"), dict):
            new_data["diversity_attributes"] = dict(original.data["diversity_attributes"])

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
        raise AppearanceWorkflowError(
            f"CharacterAppearance '{new_entity_id}' vanished after being created."
        )
    return refreshed


def revision_history(appearance_id: str, *, canon: Canon) -> tuple[CanonEntity, ...]:
    """Every revision in this `CharacterAppearance`'s chain, oldest
    first, found by walking `previous_revision_id` pointers backward
    from `appearance_id` and forward (any entity whose own
    `previous_revision_id` names one of the entities already found) --
    AC-8's "previous revisions remain accessible via version history"
    surfaced as a single ordered list the Studio can render directly,
    the record identified by `appearance_id` included."""

    entity = canon.entities.get(appearance_id)
    if entity is None or entity.type != "CharacterAppearance":
        return ()

    by_id = {e.id: e for e in canon.by_type("CharacterAppearance")}

    chain: list[CanonEntity] = [entity]

    # Walk backward to the root.
    cursor = entity
    while True:
        previous_id = str(cursor.data.get("previous_revision_id") or "").strip()
        previous = by_id.get(previous_id) if previous_id else None
        if previous is None:
            break
        chain.insert(0, previous)
        cursor = previous

    # Walk forward from the root to any newer revisions.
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
