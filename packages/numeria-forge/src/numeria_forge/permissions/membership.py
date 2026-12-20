"""Shared `WorkspaceMembership` mutation logic (v0.82.0 --
"Permissions Studio").

v0.81.0 built one centralized place for the authorization *question*
("roles -> capabilities -> can()/require()") specifically so no
caller would ever need to reimplement role semantics. This module is
the sibling guarantee for the mutation *side*: the bootstrap rule
(first member must be Owner, no `--as-user` needed yet), ownership-
transfer gating (`workspace.owner.change`, owner-only), and
final-owner protection (the sole active Owner can never be demoted or
removed) all lived inline inside `commands/workspace.py`'s three
`member_*` Typer commands in v0.81.0 -- fine when the CLI was the only
caller, but this release adds a second one (Studio's `/api/workspaces/
{id}/members` endpoints), and duplicating that logic in
`apps/studio/backend` would be exactly the "scattered ownership rule"
mistake v0.81.0's own evaluator was built to avoid, just moved one
layer up. So the CLI's three commands now delegate here instead of
carrying the logic themselves -- see `commands/workspace.py`'s
`member_add_command`/`member_role_command`/`member_remove_command`,
each now a thin translate-`MembershipError`-to-console layer over the
functions below.

Every function here loads its own fresh `Canon` (`CanonLoader().load
(knowledge_root)`), matching the CLI's own per-invocation freshness --
a caller that holds a longer-lived cached model (Studio's
`compiler_service`) is responsible for invalidating its own cache
after calling one of these, the same way `compiler_service.compile()`
already invalidates it after a real compile.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from numeria_forge.commands._workspace_shared import (
    next_entity_id,
    slugify,
    write_entity,
)
from numeria_forge.integrity import open_canon_write, update_record_file
from numeria_forge.domain.canon import CanonEntity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.permissions.roles import ROLES
from numeria_forge.permissions.service import ACTIVE, PermissionDenied, require, resolve_user


class MembershipError(Exception):
    """Raised by every function in this module -- a stable `code`
    (never just prose), the same discipline `PermissionDenied` set in
    v0.81.0, so both the CLI and Studio's backend can react to *why*
    a mutation was rejected without pattern-matching message text.
    When the underlying rejection is an authorization failure, `code`
    and `message` are carried through verbatim from the
    `PermissionDenied` that caused it -- one denial, one code,
    regardless of which surface asked.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


NO_WORKSPACE = "membership.error.no-workspace"
NO_USER = "membership.error.no-user"
INVALID_ROLE = "membership.error.invalid-role"
BOOTSTRAP_ROLE_REQUIRED = "membership.error.bootstrap-role-required"
BOOTSTRAP_CLI_ONLY = "membership.error.bootstrap-cli-only"
ACTOR_REQUIRED = "membership.error.actor-required"
ALREADY_MEMBER = "membership.error.already-member"
NOT_A_MEMBER = "membership.error.not-a-member"
FINAL_OWNER = "membership.error.final-owner"
NOT_AN_OWNER = "membership.error.not-an-owner"


@dataclass(frozen=True, slots=True)
class MembershipChange:
    """What every mutation function below returns -- enough for a
    caller to render a confirmation or build a response model without
    re-reading the Canon."""

    membership_id: str
    user_id: str
    workspace_id: str
    role: str
    membership_status: str
    path: Path


def _active_memberships(canon, workspace_id: str) -> list[CanonEntity]:
    return [
        m
        for m in canon.by_type("WorkspaceMembership")
        if m.get("workspace") == workspace_id and m.get("membership_status") == ACTIVE
    ]


def _active_owner_count(canon, workspace_id: str) -> int:
    return sum(
        1 for m in _active_memberships(canon, workspace_id) if m.get("role") == "owner"
    )


def _membership_for(canon, workspace_id: str, user_id: str) -> CanonEntity | None:
    for m in _active_memberships(canon, workspace_id):
        if m.get("user") == user_id:
            return m
    return None


def _is_sole_active_owner(canon, workspace_id: str, user_id: str) -> bool:
    membership = _membership_for(canon, workspace_id, user_id)
    return (
        membership is not None
        and membership.get("role") == "owner"
        and _active_owner_count(canon, workspace_id) <= 1
    )


def _membership_yaml(
    *, entity_id: str, name: str, slug: str, user_id: str, workspace_id: str,
    role: str, membership_status: str = ACTIVE,
) -> str:
    data: dict = {
        "id": entity_id,
        "name": name,
        "type": "WorkspaceMembership",
        "status": "CANON",
        "version": "1.0.0",
        "slug": slug,
        "user": user_id,
        "workspace": workspace_id,
        "role": role,
        "membership_status": membership_status,
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _require(canon, actor: str, action: str, workspace_id: str) -> None:
    try:
        require(canon, actor, action, workspace_id=workspace_id)
    except PermissionDenied as error:
        raise MembershipError(error.code, error.message) from error


def add_member(
    knowledge_root: Path, *, workspace_id: str, user: str, role: str, actor: str | None,
    allow_first_owner_bootstrap: bool = False,
) -> MembershipChange:
    """Declare a `WorkspaceMembership` connecting `user` to
    `workspace_id` with `role`. Bootstrap: the first membership on a
    Workspace with zero active members needs no `actor` but must be
    `role == "owner"`. Every membership after the first requires an
    `actor` holding `members.manage`."""

    if role not in ROLES:
        raise MembershipError(INVALID_ROLE, f"'{role}' is not one of: {', '.join(ROLES)}")

    canon = CanonLoader().load(knowledge_root)

    if workspace_id not in {e.id for e in canon.by_type("Workspace")}:
        raise MembershipError(NO_WORKSPACE, f"no Workspace found with id '{workspace_id}'")

    target_user = resolve_user(canon, user)
    if target_user is None:
        raise MembershipError(NO_USER, f"no User found matching '{user}'")

    existing = _active_memberships(canon, workspace_id)

    if existing:
        if not actor:
            raise MembershipError(
                ACTOR_REQUIRED, "an acting user is required -- this Workspace already has members."
            )
        _require(canon, actor, "members.manage", workspace_id)
    elif role != "owner":
        raise MembershipError(
            BOOTSTRAP_ROLE_REQUIRED,
            "this Workspace has no members yet -- its first member must be role owner.",
        )
    elif not allow_first_owner_bootstrap:
        raise MembershipError(
            BOOTSTRAP_CLI_ONLY,
            "the first owner must be added from the local CLI.",
        )

    if _membership_for(canon, workspace_id, target_user.id) is not None:
        raise MembershipError(
            ALREADY_MEMBER, f"'{user}' is already an active member of '{workspace_id}'"
        )

    is_bootstrap = not existing
    with open_canon_write(
        knowledge_root,
        setup_bootstrap_workspace_id=workspace_id if is_bootstrap else None,
    ):
        entity_id = next_entity_id(knowledge_root, "WorkspaceMembership")
        slug = slugify(f"{target_user.get('slug') or target_user.id} {role} of {workspace_id}")
        name = f"{target_user.get('display_name') or target_user.id} -- {role} of {workspace_id}"

        body = _membership_yaml(
            entity_id=entity_id, name=name, slug=slug,
            user_id=target_user.id, workspace_id=workspace_id, role=role,
        )
        path = write_entity(
            knowledge_root, collection="memberships", entity_id=entity_id, slug=slug, yaml_body=body,
        )

    return MembershipChange(
        membership_id=entity_id, user_id=target_user.id, workspace_id=workspace_id,
        role=role, membership_status=ACTIVE, path=path,
    )


def change_role(
    knowledge_root: Path, *, workspace_id: str, user: str, new_role: str, actor: str,
) -> MembershipChange:
    """Change an existing member's role in place. Transferring
    ownership (`new_role == "owner"`, or demoting someone who
    currently holds it) requires `actor` to hold `workspace.owner.
    change`; every other role change requires `members.manage`. The
    sole active Owner can never be demoted, by anyone, including
    themselves."""

    if new_role not in ROLES:
        raise MembershipError(INVALID_ROLE, f"'{new_role}' is not one of: {', '.join(ROLES)}")

    canon = CanonLoader().load(knowledge_root)
    target_user = resolve_user(canon, user)

    if target_user is None:
        raise MembershipError(NO_USER, f"no User found matching '{user}'")

    membership = _membership_for(canon, workspace_id, target_user.id)

    if membership is None:
        raise MembershipError(
            NOT_A_MEMBER, f"'{user}' is not an active member of '{workspace_id}'"
        )

    is_ownership_change = new_role == "owner" or membership.get("role") == "owner"
    action = "workspace.owner.change" if is_ownership_change else "members.manage"
    _require(canon, actor, action, workspace_id)

    if membership.get("role") == "owner" and new_role != "owner":
        if _is_sole_active_owner(canon, workspace_id, target_user.id):
            raise MembershipError(
                FINAL_OWNER,
                f"cannot demote the final active Owner of '{workspace_id}' -- "
                "transfer ownership to someone else first.",
            )

    body = _membership_yaml(
        entity_id=membership.id,
        name=str(membership.get("name") or membership.id),
        slug=str(membership.get("slug") or slugify(membership.id)),
        user_id=target_user.id, workspace_id=workspace_id, role=new_role,
    )
    update_record_file(membership.source_path, body, canon_id=membership.id)

    return MembershipChange(
        membership_id=membership.id, user_id=target_user.id, workspace_id=workspace_id,
        role=new_role, membership_status=ACTIVE, path=membership.source_path,
    )


def remove_member(
    knowledge_root: Path, *, workspace_id: str, user: str, actor: str,
) -> MembershipChange:
    """Revoke a member's access (`membership_status: revoked`, not a
    file delete -- history stays as an audit trail). The sole active
    Owner can never be removed."""

    canon = CanonLoader().load(knowledge_root)
    target_user = resolve_user(canon, user)

    if target_user is None:
        raise MembershipError(NO_USER, f"no User found matching '{user}'")

    membership = _membership_for(canon, workspace_id, target_user.id)

    if membership is None:
        raise MembershipError(
            NOT_A_MEMBER, f"'{user}' is not an active member of '{workspace_id}'"
        )

    _require(canon, actor, "members.manage", workspace_id)

    if _is_sole_active_owner(canon, workspace_id, target_user.id):
        raise MembershipError(
            FINAL_OWNER,
            f"cannot remove the final active Owner of '{workspace_id}' -- "
            "transfer ownership to someone else first.",
        )

    data = yaml.safe_load(membership.source_path.read_text(encoding="utf-8"))
    data["membership_status"] = "revoked"
    update_record_file(
        membership.source_path,
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        canon_id=membership.id,
    )

    return MembershipChange(
        membership_id=membership.id, user_id=target_user.id, workspace_id=workspace_id,
        role=str(membership.get("role")), membership_status="revoked",
        path=membership.source_path,
    )


def transfer_ownership(
    knowledge_root: Path, *, workspace_id: str, to_user: str, actor: str,
    demote_to: str = "administrator",
) -> tuple[MembershipChange, MembershipChange | None]:
    """A convenience, atomic wrapper over `change_role()` for the
    common "hand off ownership" case Studio's brief calls out as its
    own endpoint: promote `to_user` to Owner, then step `actor` down
    to `demote_to` (default administrator) -- distinct from simply
    adding a co-owner via `change_role(..., new_role="owner")` alone,
    which leaves the original Owner as an owner too.

    `actor` must currently hold `owner` on this Workspace (only an
    Owner can transfer ownership -- `change_role`'s own
    `workspace.owner.change` gate enforces this for the promotion
    step). If `actor` is not the sole active Owner (a co-owner already
    exists), only the promotion happens -- there is no single "the"
    owner to demote, so the second return value is `None`.
    """

    if demote_to not in ROLES or demote_to == "owner":
        raise MembershipError(
            INVALID_ROLE, f"'{demote_to}' is not a valid role to demote to"
        )

    canon = CanonLoader().load(knowledge_root)
    actor_user = resolve_user(canon, actor)

    if actor_user is None:
        raise MembershipError(NO_USER, f"no User found matching '{actor}'")

    actor_membership = _membership_for(canon, workspace_id, actor_user.id)

    if actor_membership is None or actor_membership.get("role") != "owner":
        raise MembershipError(
            NOT_AN_OWNER,
            f"'{actor}' does not currently hold owner on '{workspace_id}' -- "
            "only an Owner can transfer ownership.",
        )

    was_sole_owner = _active_owner_count(canon, workspace_id) <= 1

    promotion = change_role(
        knowledge_root, workspace_id=workspace_id, user=to_user, new_role="owner", actor=actor,
    )

    if not was_sole_owner:
        return promotion, None

    demotion = change_role(
        knowledge_root, workspace_id=workspace_id, user=actor_user.id,
        new_role=demote_to, actor=actor_user.id,
    )
    return promotion, demotion
