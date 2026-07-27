"""`numeria_forge.permissions` -- the central `can`/`require` evaluator
(v0.81.0 -- "Permission Foundation").

Builds a bare `Canon` directly (no ontology/knowledge-model needed --
`WorkspaceMembership` is a plain entity type, not a governed
relationship, so `permissions.service` only ever does linear
`canon.by_type(...)` scans), the same lightweight pattern
`tests/domain/canon/validation/test_relationships.py` and
`test_project_reference.py` use.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.domain.canon import Canon, CanonEntity
from numeria_forge.permissions import CAPABILITIES, PermissionDenied, can, require, resolve_user, role_for


def make_entity(entity_id: str, entity_type: str, path: str, **data) -> CanonEntity:
    return CanonEntity(id=entity_id, type=entity_type, source_path=Path(path), data=data)


def _canon_with_owner(tmp_path: Path) -> Canon:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-WS-000001"] = make_entity(
        "NUM-WS-000001", "Workspace", "knowledge/workspaces/a/entity.yaml"
    )
    canon.entities["NUM-USR-000001"] = make_entity(
        "NUM-USR-000001",
        "User",
        "knowledge/users/a/entity.yaml",
        email="owner@example.com",
        display_name="Owner Olive",
        account_status="active",
    )
    canon.entities["NUM-MEM-000001"] = make_entity(
        "NUM-MEM-000001",
        "WorkspaceMembership",
        "knowledge/memberships/a/entity.yaml",
        user="NUM-USR-000001",
        workspace="NUM-WS-000001",
        role="owner",
        membership_status="active",
    )

    return canon


def _add_member(canon: Canon, *, mem_id: str, user_id: str, email: str, role: str) -> None:
    canon.entities[user_id] = make_entity(
        user_id,
        "User",
        f"knowledge/users/{user_id}/entity.yaml",
        email=email,
        display_name=email.split("@")[0].title(),
        account_status="active",
    )
    canon.entities[mem_id] = make_entity(
        mem_id,
        "WorkspaceMembership",
        f"knowledge/memberships/{mem_id}/entity.yaml",
        user=user_id,
        workspace="NUM-WS-000001",
        role=role,
        membership_status="active",
    )


def test_capability_table_has_nine_actions() -> None:
    assert set(CAPABILITIES) == {
        "workspace.read",
        "canon.write",
        "media.generate",
        "media.approve",
        "media.publish",
        "compile.run",
        "project.manage",
        "members.manage",
        "workspace.owner.change",
    }


def test_resolve_user_by_id_and_email(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)

    assert resolve_user(canon, "NUM-USR-000001").id == "NUM-USR-000001"
    assert resolve_user(canon, "owner@example.com").id == "NUM-USR-000001"
    assert resolve_user(canon, "nobody@example.com") is None


def test_owner_can_do_everything(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)

    for action in CAPABILITIES:
        assert can(canon, "owner@example.com", action, workspace_id="NUM-WS-000001") is True


def test_editor_boundaries(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)
    _add_member(canon, mem_id="NUM-MEM-000002", user_id="NUM-USR-000002", email="eve@example.com", role="editor")

    assert can(canon, "eve@example.com", "canon.write", workspace_id="NUM-WS-000001") is True
    assert can(canon, "eve@example.com", "media.generate", workspace_id="NUM-WS-000001") is True
    assert can(canon, "eve@example.com", "media.approve", workspace_id="NUM-WS-000001") is False
    assert can(canon, "eve@example.com", "media.publish", workspace_id="NUM-WS-000001") is False


def test_reviewer_boundaries(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)
    _add_member(canon, mem_id="NUM-MEM-000002", user_id="NUM-USR-000002", email="rae@example.com", role="reviewer")

    assert can(canon, "rae@example.com", "media.approve", workspace_id="NUM-WS-000001") is True
    assert can(canon, "rae@example.com", "media.publish", workspace_id="NUM-WS-000001") is True
    assert can(canon, "rae@example.com", "canon.write", workspace_id="NUM-WS-000001") is False


def test_viewer_boundaries(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)
    _add_member(canon, mem_id="NUM-MEM-000002", user_id="NUM-USR-000002", email="vic@example.com", role="viewer")

    assert can(canon, "vic@example.com", "workspace.read", workspace_id="NUM-WS-000001") is True
    assert can(canon, "vic@example.com", "canon.write", workspace_id="NUM-WS-000001") is False
    assert can(canon, "vic@example.com", "media.generate", workspace_id="NUM-WS-000001") is False


def test_non_member_denied(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)

    assert can(canon, "nobody@example.com", "workspace.read", workspace_id="NUM-WS-000001") is False


def test_inactive_user_denied_even_with_membership(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)
    canon.entities["NUM-USR-000001"].data["account_status"] = "inactive"

    assert can(canon, "owner@example.com", "workspace.read", workspace_id="NUM-WS-000001") is False


def test_revoked_membership_denied(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)
    canon.entities["NUM-MEM-000001"].data["membership_status"] = "revoked"

    assert can(canon, "owner@example.com", "workspace.read", workspace_id="NUM-WS-000001") is False


def test_wrong_workspace_denied(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)

    assert can(canon, "owner@example.com", "workspace.read", workspace_id="NUM-WS-999999") is False


def test_unknown_action_denied(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)

    assert can(canon, "owner@example.com", "not.a.real.action", workspace_id="NUM-WS-000001") is False


def test_require_raises_permission_denied_with_stable_code(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)
    _add_member(canon, mem_id="NUM-MEM-000002", user_id="NUM-USR-000002", email="vic@example.com", role="viewer")

    try:
        require(canon, "vic@example.com", "canon.write", workspace_id="NUM-WS-000001")
        assert False, "expected PermissionDenied"
    except PermissionDenied as error:
        assert error.code == "permissions.denied.role-insufficient"
        assert error.action == "canon.write"


def test_require_passes_silently_when_allowed(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)
    require(canon, "owner@example.com", "workspace.read", workspace_id="NUM-WS-000001")


def test_role_for_returns_none_for_non_member(tmp_path: Path) -> None:
    canon = _canon_with_owner(tmp_path)
    assert role_for(canon, "NUM-USR-999999", "NUM-WS-000001") is None
