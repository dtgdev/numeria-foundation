"""`forge user`, `forge workspace member`, `forge permission check`, and
the `--as-user`-gated `forge project create`/`reference add/remove` --
CLI tests (v0.81.0 -- "Permission Foundation").

Uses `typer.testing.CliRunner` for real CLI invocation, the same
pattern `tests/test_cli_project_reference.py` uses. `_seed_foundation`
below builds a Workspace + Project + a couple of global entities via
`forge init` and direct `entity.yaml` authoring -- deliberately with
*zero* `WorkspaceMembership` entities declared, so each test opts a
Workspace into the permission system on its own terms (bootstrap,
second-member gating, etc.), matching this release's backward-
compatible/opt-in design (see `commands/project.py`'s `_guard` and
`commands/workspace.py`'s `member_add_command` docstrings).
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from typer.testing import CliRunner

from numeria_forge.cli import app

runner = CliRunner()


def _write_entity(directory: Path, **fields: object) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


def _seed_foundation(tmp_path: Path) -> None:
    """`forge init` plus one Workspace, one Project inside it, and one
    global Character -- no Users or Memberships declared yet. Each
    test adds those itself via the real CLI so the bootstrap/gating
    behavior under test is exercised end-to-end, not pre-baked into
    the fixture."""

    init_result = runner.invoke(app, ["init", str(tmp_path)])
    assert init_result.exit_code == 0

    knowledge_root = tmp_path / "knowledge"

    _write_entity(
        knowledge_root / "workspaces" / "main",
        id="NUM-WS-000001", type="Workspace", status="CANON", version="1.0.0",
        name="Main", slug="main",
    )
    _write_entity(
        knowledge_root / "projects" / "alpha",
        id="NUM-PROJ-000001", type="Project", status="CANON", version="1.0.0",
        name="Alpha", slug="alpha", workspace={"id": "NUM-WS-000001"},
    )
    _write_entity(
        knowledge_root / "characters" / "detective",
        id="NUM-CHR-000001", type="Character", status="CANON", version="1.0.0",
        name="Detective Derivative",
    )
    manifest_path = tmp_path / "numeria.yaml"
    manifest = yaml.safe_load(manifest_path.read_text())
    manifest["canon"] = {"governing_workspace": "NUM-WS-000001"}
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")

def _create_user(tmp_path: Path, email: str, display_name: str) -> None:
    canon = tmp_path / "knowledge"
    if any(
        (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("email") == email
        for path in canon.glob("users/*/entity.yaml")
    ):
        return
    # Seed test identities directly as synthetic fixture data. These
    # permission tests need actors before the first-owner bootstrap; the
    # CLI user-create path is exercised only after setup below.
    ids = [
        int((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("id", "NUM-USR-000000").split("-")[-1])
        for path in canon.glob("users/*/entity.yaml")
    ]
    entity_id = f"NUM-USR-{max(ids, default=0) + 1:06d}"
    slug = email.split("@")[0]
    _write_entity(
        canon / "users" / f"{entity_id}-{slug}",
        id=entity_id, type="User", status="CANON", version="1.0.0",
        name=display_name, slug=slug, email=email, display_name=display_name,
        account_status="active",
    )


def _add_member(tmp_path: Path, *, user: str, role: str, as_user: str | None = None):
    args = ["workspace", "member", "add", "NUM-WS-000001", user, "--role", role, "--path", str(tmp_path)]
    if as_user:
        args += ["--as-user", as_user]
    return runner.invoke(app, args)


# ------------------------------------------------------------- forge user


def test_user_create_and_list(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    created = runner.invoke(
        app,
        ["user", "create", "new@example.com", "--display-name", "New User", "--path", str(tmp_path)],
    )
    assert created.exit_code == 0, created.stdout

    result = runner.invoke(app, ["user", "list", "--path", str(tmp_path), "--json"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data[0]["email"] == "owner@example.com"
    assert data[0]["account_status"] == "active"


def test_user_create_duplicate_email_exits_1(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")

    result = runner.invoke(
        app,
        [
            "user", "create", "owner@example.com",
            "--display-name", "Someone Else", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "already exists" in result.stdout


# ---------------------------------------------------- forge workspace member


def test_member_add_bootstraps_first_owner_without_as_user(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")

    result = _add_member(tmp_path, user="owner@example.com", role="owner")
    assert result.exit_code == 0, result.stdout
    assert "Added" in result.stdout


def test_canon_access_check_is_read_only_and_ready_after_cli_bootstrap(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    before = sorted(path.read_bytes() for path in (tmp_path / "knowledge").rglob("entity.yaml"))
    not_ready = runner.invoke(app, ["canon", "access", "check", "--path", str(tmp_path), "--json"])
    assert not_ready.exit_code == 1
    assert '"ready": false' in not_ready.stdout
    assert sorted(path.read_bytes() for path in (tmp_path / "knowledge").rglob("entity.yaml")) == before

    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    bootstrap = _add_member(tmp_path, user="owner@example.com", role="owner")
    assert bootstrap.exit_code == 0, bootstrap.stdout
    ready = runner.invoke(app, ["canon", "access", "check", "--path", str(tmp_path), "--json"])
    assert ready.exit_code == 0, ready.stdout
    assert '"ready": true' in ready.stdout


def test_legacy_animation_edit_refuses_before_access_setup(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    before = {
        str(path.relative_to(tmp_path)): path.read_bytes()
        for folder in (tmp_path / "knowledge", tmp_path / "canon-integrity")
        if folder.exists()
        for path in folder.rglob("*")
        if path.is_file() and path.name != ".write.lock"
    }

    result = runner.invoke(
        app,
        ["animation", "edit", "NUM-ANIMDIR-000001", "--path", str(tmp_path)],
    )

    assert result.exit_code == 1
    assert "canon_access_not_configured" in result.stdout
    after = {
        str(path.relative_to(tmp_path)): path.read_bytes()
        for folder in (tmp_path / "knowledge", tmp_path / "canon-integrity")
        if folder.exists()
        for path in folder.rglob("*")
        if path.is_file() and path.name != ".write.lock"
    }
    assert after == before


def _canon_snapshot(tmp_path: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(tmp_path)): path.read_bytes()
        for folder in (tmp_path / "knowledge", tmp_path / "canon-integrity")
        if folder.exists()
        for path in folder.rglob("*")
        if path.is_file() and path.name != ".write.lock"
    }


def test_legacy_book_release_refuses_before_access_setup(tmp_path: Path) -> None:
    """A0: `release_book()` still writes its entity directly (until A-2),
    so it must refuse before access setup and leave Canon, the ledger
    and the journal byte-identical."""

    _seed_foundation(tmp_path)
    _write_entity(
        tmp_path / "knowledge" / "productions" / "fix-release",
        id="NUM-PROD-000001", type="Production", status="CANON", version="1.0.0",
        name="FIX Release Production", slug="fix-release",
    )
    before = _canon_snapshot(tmp_path)

    result = runner.invoke(
        app,
        [
            "production", "release", "NUM-PROD-000001",
            "--version", "1.0", "--by", "FIX Owner",
            "--path", str(tmp_path),
        ],
    )

    assert result.exit_code == 1, result.stdout
    assert "canon_access_not_configured" in result.stdout
    assert _canon_snapshot(tmp_path) == before


def test_release_book_function_refuses_before_access_setup(tmp_path: Path) -> None:
    """The same refusal through the library call the Studio release
    route and PublishingAgent use, ahead of any readiness check."""

    import pytest

    from numeria_forge.canon_access import CanonAccessNotConfigured
    from numeria_forge.knowledge import CanonicalKnowledgeModel
    from numeria_forge.production import release_book

    _seed_foundation(tmp_path)
    _write_entity(
        tmp_path / "knowledge" / "productions" / "fix-release",
        id="NUM-PROD-000001", type="Production", status="CANON", version="1.0.0",
        name="FIX Release Production", slug="fix-release",
    )
    before = _canon_snapshot(tmp_path)
    query = CanonicalKnowledgeModel.build_from_root(tmp_path / "knowledge").query

    with pytest.raises(CanonAccessNotConfigured):
        release_book("NUM-PROD-000001", "1.0", released_by="FIX Owner", query=query)

    assert _canon_snapshot(tmp_path) == before


def test_cli_reads_still_work_before_access_setup(tmp_path: Path) -> None:
    """A0: incomplete setup refuses writes but not reads."""

    _seed_foundation(tmp_path)
    before = _canon_snapshot(tmp_path)

    listed = runner.invoke(app, ["user", "list", "--path", str(tmp_path), "--json"])
    assert listed.exit_code == 0, listed.stdout
    assert json.loads(listed.stdout) == []

    refs = runner.invoke(
        app, ["project", "reference", "list", "NUM-PROJ-000001", "--path", str(tmp_path)]
    )
    assert refs.exit_code == 0, refs.stdout

    write = runner.invoke(
        app,
        ["project", "create", "Beta", "--workspace", "NUM-WS-000001", "--path", str(tmp_path)],
    )
    assert write.exit_code == 1
    assert "canon_access_not_configured" in write.stdout
    assert _canon_snapshot(tmp_path) == before


def test_member_add_first_member_must_be_owner(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "eve@example.com", "Eve Editor")

    result = _add_member(tmp_path, user="eve@example.com", role="editor")
    assert result.exit_code == 1
    assert "first member must be role owner" in result.stdout


def test_member_add_second_member_requires_as_user(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "eve@example.com", "Eve Editor")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = _add_member(tmp_path, user="eve@example.com", role="editor")
    assert result.exit_code == 1
    assert "acting user is required" in result.stdout


def test_member_add_second_member_succeeds_with_owner_as_user(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "eve@example.com", "Eve Editor")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = _add_member(tmp_path, user="eve@example.com", role="editor", as_user="owner@example.com")
    assert result.exit_code == 0, result.stdout


def test_member_add_editor_cannot_add_members(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "eve@example.com", "Eve Editor")
    _create_user(tmp_path, "vic@example.com", "Vic Viewer")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    _add_member(tmp_path, user="eve@example.com", role="editor", as_user="owner@example.com")

    result = _add_member(tmp_path, user="vic@example.com", role="viewer", as_user="eve@example.com")
    assert result.exit_code == 1
    assert "Denied" in result.stdout
    assert "permissions.denied.role-insufficient" in result.stdout


def test_member_list_shows_active_and_revoked(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "eve@example.com", "Eve Editor")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    _add_member(tmp_path, user="eve@example.com", role="editor", as_user="owner@example.com")

    runner.invoke(
        app,
        [
            "workspace", "member", "remove", "NUM-WS-000001", "eve@example.com",
            "--as-user", "owner@example.com", "--path", str(tmp_path),
        ],
    )

    result = runner.invoke(
        app, ["workspace", "member", "list", "NUM-WS-000001", "--path", str(tmp_path), "--json"]
    )
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    statuses = {row["user_id"]: row["membership_status"] for row in data}
    assert len(data) == 2
    assert list(statuses.values()).count("active") == 1
    assert list(statuses.values()).count("revoked") == 1


def test_member_role_owner_can_change_roles(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "eve@example.com", "Eve Editor")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    _add_member(tmp_path, user="eve@example.com", role="editor", as_user="owner@example.com")

    result = runner.invoke(
        app,
        [
            "workspace", "member", "role", "NUM-WS-000001", "eve@example.com", "reviewer",
            "--as-user", "owner@example.com", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.stdout
    assert "is now reviewer" in result.stdout


def test_member_role_administrator_cannot_demote_owner(tmp_path: Path) -> None:
    """Ownership transfer (demoting an Owner, or promoting to Owner)
    requires `workspace.owner.change`, which only an Owner holds --
    an Administrator holds `members.manage` but not this."""

    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "second@example.com", "Second Owner")
    _create_user(tmp_path, "admin@example.com", "Ada Admin")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    _add_member(tmp_path, user="second@example.com", role="owner", as_user="owner@example.com")
    _add_member(tmp_path, user="admin@example.com", role="administrator", as_user="owner@example.com")

    result = runner.invoke(
        app,
        [
            "workspace", "member", "role", "NUM-WS-000001", "second@example.com", "editor",
            "--as-user", "admin@example.com", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "Denied" in result.stdout


def test_member_role_cannot_demote_sole_owner(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = runner.invoke(
        app,
        [
            "workspace", "member", "role", "NUM-WS-000001", "owner@example.com", "editor",
            "--as-user", "owner@example.com", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "cannot demote the final active Owner" in result.stdout


def test_member_remove_sole_owner_exits_1(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = runner.invoke(
        app,
        [
            "workspace", "member", "remove", "NUM-WS-000001", "owner@example.com",
            "--as-user", "owner@example.com", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "cannot remove the final active Owner" in result.stdout


def test_member_remove_non_owner_by_owner_succeeds(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "eve@example.com", "Eve Editor")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    _add_member(tmp_path, user="eve@example.com", role="editor", as_user="owner@example.com")

    result = runner.invoke(
        app,
        [
            "workspace", "member", "remove", "NUM-WS-000001", "eve@example.com",
            "--as-user", "owner@example.com", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.stdout
    assert "Removed" in result.stdout


# --------------------------------------------- backward compatibility & gating


def test_project_create_is_refused_until_workspace_access_is_ready(tmp_path: Path) -> None:
    """A0 blocks Canon writes until the governing workspace has an owner."""

    _seed_foundation(tmp_path)

    result = runner.invoke(
        app,
        ["project", "create", "Beta", "--workspace", "NUM-WS-000001", "--path", str(tmp_path)],
    )
    assert result.exit_code == 1, result.stdout
    assert "canon_access_not_configured" in result.stdout
    assert not (tmp_path / "knowledge" / "projects" / "NUM-PROJ-000002-beta" / "entity.yaml").exists()


def test_project_create_requires_as_user_once_workspace_has_members(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = runner.invoke(
        app,
        ["project", "create", "Beta", "--workspace", "NUM-WS-000001", "--path", str(tmp_path)],
    )
    assert result.exit_code == 1
    assert "--as-user is required" in result.stdout


def test_project_create_succeeds_with_authorized_as_user(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = runner.invoke(
        app,
        [
            "project", "create", "Beta", "--workspace", "NUM-WS-000001",
            "--as-user", "owner@example.com", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.stdout


def test_project_create_viewer_denied(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "vic@example.com", "Vic Viewer")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    _add_member(tmp_path, user="vic@example.com", role="viewer", as_user="owner@example.com")

    result = runner.invoke(
        app,
        [
            "project", "create", "Beta", "--workspace", "NUM-WS-000001",
            "--as-user", "vic@example.com", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "Denied" in result.stdout


def test_reference_add_requires_as_user_once_workspace_has_members(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = runner.invoke(
        app,
        [
            "project", "reference", "add", "NUM-PROJ-000001", "NUM-CHR-000001",
            "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "--as-user is required" in result.stdout


def test_reference_add_succeeds_for_editor(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "eve@example.com", "Eve Editor")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    _add_member(tmp_path, user="eve@example.com", role="editor", as_user="owner@example.com")

    result = runner.invoke(
        app,
        [
            "project", "reference", "add", "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "eve@example.com", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.stdout


def test_reference_remove_denied_for_reviewer(tmp_path: Path) -> None:
    """Reviewer holds `media.approve`/`media.publish`, not
    `project.manage` -- can approve/publish but not edit Canon
    references."""

    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "rae@example.com", "Rae Reviewer")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    _add_member(tmp_path, user="rae@example.com", role="reviewer", as_user="owner@example.com")

    runner.invoke(
        app,
        [
            "project", "reference", "add", "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "owner@example.com", "--path", str(tmp_path),
        ],
    )

    result = runner.invoke(
        app,
        [
            "project", "reference", "remove", "NUM-PROJ-000001", "NUM-CHR-000001",
            "--as-user", "rae@example.com", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "Denied" in result.stdout


# ------------------------------------------------------- forge permission check


def test_permission_check_allowed_exits_0(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = runner.invoke(
        app,
        [
            "permission", "check",
            "--user", "owner@example.com", "--workspace", "NUM-WS-000001",
            "--action", "media.publish", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 0
    assert "ALLOWED" in result.stdout


def test_permission_check_denied_exits_1(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "eve@example.com", "Eve Editor")
    _add_member(tmp_path, user="owner@example.com", role="owner")
    _add_member(tmp_path, user="eve@example.com", role="editor", as_user="owner@example.com")

    result = runner.invoke(
        app,
        [
            "permission", "check",
            "--user", "eve@example.com", "--workspace", "NUM-WS-000001",
            "--action", "media.publish", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "DENIED" in result.stdout


def test_permission_check_non_member_denied(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _create_user(tmp_path, "stranger@example.com", "A Stranger")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = runner.invoke(
        app,
        [
            "permission", "check",
            "--user", "stranger@example.com", "--workspace", "NUM-WS-000001",
            "--action", "workspace.read", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "DENIED" in result.stdout


def test_permission_check_unknown_action_exits_1(tmp_path: Path) -> None:
    _seed_foundation(tmp_path)
    _create_user(tmp_path, "owner@example.com", "Owner Olive")
    _add_member(tmp_path, user="owner@example.com", role="owner")

    result = runner.invoke(
        app,
        [
            "permission", "check",
            "--user", "owner@example.com", "--workspace", "NUM-WS-000001",
            "--action", "not.a.real.action", "--path", str(tmp_path),
        ],
    )
    assert result.exit_code == 1
    assert "not a recognized capability" in result.stdout
