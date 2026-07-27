"""`MembershipValidator` -- `User`/`WorkspaceMembership` integrity
beyond bare-ID resolution (v0.81.0 -- "Permission Foundation").

`user`/`workspace` resolving to real entities of the right type is
`CrossReferenceIntegrityValidator`'s job (free, once `User` and
`WorkspaceMembership` are registered in `PREFIX_BY_TYPE`) -- not
re-tested here. This file only exercises what's genuinely new:
recognized roles, duplicate active memberships, inactive-user-active-
membership, and the "every membership-enabled Workspace keeps an
active Owner" invariant. Same lightweight bare-`Canon` pattern as
`test_project_reference.py`.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation import CanonSeverity
from numeria_forge.domain.canon.validation.permissions import MembershipValidator

from .conftest import context_for, make_entity


def _user(canon: Canon, user_id: str, *, account_status: str = "active") -> None:
    canon.entities[user_id] = make_entity(
        user_id,
        "User",
        f"knowledge/users/{user_id}/entity.yaml",
        email=f"{user_id.lower()}@example.com",
        display_name=user_id,
        account_status=account_status,
    )


def _membership(
    canon: Canon,
    mem_id: str,
    *,
    user: str,
    workspace: str,
    role: str,
    membership_status: str = "active",
) -> None:
    canon.entities[mem_id] = make_entity(
        mem_id,
        "WorkspaceMembership",
        f"knowledge/memberships/{mem_id}/entity.yaml",
        user=user,
        workspace=workspace,
        role=role,
        membership_status=membership_status,
    )


def test_no_memberships_passes(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    diagnostics = MembershipValidator().validate(context_for(canon)).diagnostics
    assert diagnostics == ()


def test_single_active_owner_passes(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-WS-000001"] = make_entity(
        "NUM-WS-000001", "Workspace", "knowledge/workspaces/a/entity.yaml"
    )
    _user(canon, "NUM-USR-000001")
    _membership(canon, "NUM-MEM-000001", user="NUM-USR-000001", workspace="NUM-WS-000001", role="owner")

    diagnostics = MembershipValidator().validate(context_for(canon)).diagnostics
    assert diagnostics == ()


def test_unrecognized_role_is_error(tmp_path: Path) -> None:
    """A separate, real Owner is seeded alongside the bad-role member
    so the only diagnostic in play is the unrecognized-role one --
    without it, an unrecognized role also leaves the Workspace with no
    counted active Owner, which would additionally (and correctly)
    trip `workspace-without-active-owner`, muddying this assertion."""

    canon = Canon(root=tmp_path)

    canon.entities["NUM-WS-000001"] = make_entity(
        "NUM-WS-000001", "Workspace", "knowledge/workspaces/a/entity.yaml"
    )
    _user(canon, "NUM-USR-000001")
    _user(canon, "NUM-USR-000002")
    _membership(canon, "NUM-MEM-000001", user="NUM-USR-000001", workspace="NUM-WS-000001", role="owner")
    _membership(canon, "NUM-MEM-000002", user="NUM-USR-000002", workspace="NUM-WS-000001", role="superuser")

    diagnostics = MembershipValidator().validate(context_for(canon)).diagnostics
    assert len(diagnostics) == 1
    assert diagnostics[0].code == "canon.permissions.unrecognized-role"
    assert diagnostics[0].severity == CanonSeverity.ERROR


def test_duplicate_active_membership_is_error(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-WS-000001"] = make_entity(
        "NUM-WS-000001", "Workspace", "knowledge/workspaces/a/entity.yaml"
    )
    _user(canon, "NUM-USR-000001")
    _membership(canon, "NUM-MEM-000001", user="NUM-USR-000001", workspace="NUM-WS-000001", role="owner")
    _membership(canon, "NUM-MEM-000002", user="NUM-USR-000001", workspace="NUM-WS-000001", role="editor")

    diagnostics = MembershipValidator().validate(context_for(canon)).diagnostics
    codes = [d.code for d in diagnostics]
    assert codes.count("canon.permissions.duplicate-active-membership") == 2


def test_revoked_duplicate_does_not_count(tmp_path: Path) -> None:
    """Two memberships for the same (user, workspace) is fine as long
    as at most one is active -- role history/re-invites shouldn't
    trip this check."""

    canon = Canon(root=tmp_path)

    canon.entities["NUM-WS-000001"] = make_entity(
        "NUM-WS-000001", "Workspace", "knowledge/workspaces/a/entity.yaml"
    )
    _user(canon, "NUM-USR-000001")
    _membership(canon, "NUM-MEM-000001", user="NUM-USR-000001", workspace="NUM-WS-000001", role="owner")
    _membership(
        canon,
        "NUM-MEM-000002",
        user="NUM-USR-000001",
        workspace="NUM-WS-000001",
        role="editor",
        membership_status="revoked",
    )

    diagnostics = MembershipValidator().validate(context_for(canon)).diagnostics
    assert diagnostics == ()


def test_inactive_user_with_active_membership_is_warning(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-WS-000001"] = make_entity(
        "NUM-WS-000001", "Workspace", "knowledge/workspaces/a/entity.yaml"
    )
    _user(canon, "NUM-USR-000001")
    _user(canon, "NUM-USR-000002", account_status="inactive")
    _membership(canon, "NUM-MEM-000001", user="NUM-USR-000001", workspace="NUM-WS-000001", role="owner")
    _membership(canon, "NUM-MEM-000002", user="NUM-USR-000002", workspace="NUM-WS-000001", role="viewer")

    diagnostics = MembershipValidator().validate(context_for(canon)).diagnostics
    assert len(diagnostics) == 1
    assert diagnostics[0].code == "canon.permissions.inactive-user-active-membership"
    assert diagnostics[0].severity == CanonSeverity.WARNING


def test_workspace_with_members_but_no_owner_is_error(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-WS-000001"] = make_entity(
        "NUM-WS-000001", "Workspace", "knowledge/workspaces/a/entity.yaml"
    )
    _user(canon, "NUM-USR-000001")
    _membership(canon, "NUM-MEM-000001", user="NUM-USR-000001", workspace="NUM-WS-000001", role="editor")

    diagnostics = MembershipValidator().validate(context_for(canon)).diagnostics
    assert len(diagnostics) == 1
    assert diagnostics[0].code == "canon.permissions.workspace-without-active-owner"


def test_workspace_with_zero_memberships_is_not_flagged(tmp_path: Path) -> None:
    """A Workspace that hasn't opted into the membership system at all
    (no memberships declared) must not be flagged as ownerless --
    matches this release's opt-in backward-compatibility stance."""

    canon = Canon(root=tmp_path)

    canon.entities["NUM-WS-000001"] = make_entity(
        "NUM-WS-000001", "Workspace", "knowledge/workspaces/a/entity.yaml"
    )

    diagnostics = MembershipValidator().validate(context_for(canon)).diagnostics
    assert diagnostics == ()


def test_owner_demoted_to_revoked_no_longer_counts(tmp_path: Path) -> None:
    """A revoked former-Owner membership must not count toward
    keeping the Workspace 'owned' -- an active member with no active
    Owner is still an error even if an Owner used to exist."""

    canon = Canon(root=tmp_path)

    canon.entities["NUM-WS-000001"] = make_entity(
        "NUM-WS-000001", "Workspace", "knowledge/workspaces/a/entity.yaml"
    )
    _user(canon, "NUM-USR-000001")
    _user(canon, "NUM-USR-000002")
    _membership(
        canon,
        "NUM-MEM-000001",
        user="NUM-USR-000001",
        workspace="NUM-WS-000001",
        role="owner",
        membership_status="revoked",
    )
    _membership(canon, "NUM-MEM-000002", user="NUM-USR-000002", workspace="NUM-WS-000001", role="editor")

    diagnostics = MembershipValidator().validate(context_for(canon)).diagnostics
    assert len(diagnostics) == 1
    assert diagnostics[0].code == "canon.permissions.workspace-without-active-owner"
