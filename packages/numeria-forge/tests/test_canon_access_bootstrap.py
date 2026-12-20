"""A12 (Canon Write Access Hardening revision 5): `forge canon access
bootstrap` sets up a fresh install. Synthetic temporary roots only."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from numeria_forge.cli import app
from numeria_forge.integrity import recover_incomplete_writes
from numeria_forge.integrity.journal import CRASH_ENV
from numeria_forge.integrity.ledger import read_ledger

runner = CliRunner()

BOOTSTRAP = [
    "canon", "access", "bootstrap",
    "--workspace-name", "FIX Main",
    "--user-email", "fix-owner@example.com",
    "--display-name", "FIX Owner",
]


def _fresh(tmp_path: Path) -> Path:
    result = runner.invoke(app, ["init", str(tmp_path)])
    assert result.exit_code == 0, result.stdout
    return tmp_path


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for folder in (root / "knowledge", root / "canon-integrity")
        if folder.exists()
        for path in folder.rglob("*")
        if path.is_file() and path.name != ".write.lock"
    }


def _records(root: Path, entity_type: str) -> list[dict]:
    found = []
    for path in (root / "knowledge").rglob("entity.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if data.get("type") == entity_type:
            found.append(data)
    return found


def _counts(root: Path) -> tuple[int, int, int]:
    return tuple(len(_records(root, t)) for t in ("Workspace", "User", "WorkspaceMembership"))


def _configure(root: Path, workspace_id: str) -> None:
    manifest = root / "numeria.yaml"
    data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    data["canon"] = {"governing_workspace": workspace_id}
    manifest.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _bootstrap_json(root: Path) -> dict:
    result = runner.invoke(app, [*BOOTSTRAP, "--path", str(root), "--json"])
    assert result.exit_code == 0, result.stdout
    return json.loads(result.stdout)


def test_fresh_bootstrap_creates_three_records_in_one_event(tmp_path: Path) -> None:
    root = _fresh(tmp_path)
    manifest_before = (root / "numeria.yaml").read_bytes()
    assert _counts(root) == (0, 0, 0)

    out = _bootstrap_json(root)

    assert _counts(root) == (1, 1, 1)
    [workspace] = _records(root, "Workspace")
    [user] = _records(root, "User")
    [membership] = _records(root, "WorkspaceMembership")
    assert workspace["id"] == out["workspace"] and workspace["owner_id"] == user["id"]
    assert user["email"] == "fix-owner@example.com" and user["account_status"] == "active"
    assert membership["user"] == user["id"] and membership["workspace"] == workspace["id"]
    assert membership["role"] == "owner" and membership["membership_status"] == "active"

    rows = read_ledger(root).reservations_for_event(out["event"])
    assert sorted(r.canon_id for r in rows) == sorted([workspace["id"], user["id"], membership["id"]])
    assert out["event"].startswith("canon-access-bootstrap.local-os-user.")
    assert out["attributed_to"]["identity"] == "local-os-user"

    assert (root / "numeria.yaml").read_bytes() == manifest_before
    assert out["numeria_yaml_setting"] == {"canon": {"governing_workspace": workspace["id"]}}


def test_bootstrap_prints_the_setting_and_check_is_ready_once_added(tmp_path: Path) -> None:
    root = _fresh(tmp_path)
    result = runner.invoke(app, [*BOOTSTRAP, "--path", str(root)])
    assert result.exit_code == 0, result.stdout
    [workspace] = _records(root, "Workspace")
    [user] = _records(root, "User")
    assert f"governing_workspace: {workspace['id']}" in result.stdout
    assert "numeria.yaml was not changed" in result.stdout

    not_yet = runner.invoke(app, ["canon", "access", "check", "--path", str(root)])
    assert not_yet.exit_code == 1
    # The plain-text report must render, not just exit 1 (A-0 review fix).
    assert not_yet.exception is None or isinstance(not_yet.exception, SystemExit), repr(not_yet.exception)
    assert "NOT READY" in not_yet.stdout

    _configure(root, workspace["id"])
    ready = runner.invoke(app, ["canon", "access", "check", "--path", str(root)])
    assert ready.exit_code == 0, (ready.stdout, repr(ready.exception))
    assert "READY" in ready.stdout and "NOT READY" not in ready.stdout

    created = runner.invoke(
        app,
        ["project", "create", "FIX Alpha", "--workspace", workspace["id"],
         "--as-user", user["id"], "--path", str(root)],
    )
    assert created.exit_code == 0, created.stdout


@pytest.mark.parametrize("status", ["active", "inactive", "removed"])
def test_bootstrap_refuses_when_any_membership_exists(tmp_path: Path, status: str) -> None:
    root = _fresh(tmp_path)
    directory = root / "knowledge" / "memberships" / "fix-existing"
    directory.mkdir(parents=True)
    (directory / "entity.yaml").write_text(
        yaml.safe_dump({
            "id": "NUM-MEM-000001", "type": "WorkspaceMembership", "status": "CANON",
            "version": "1.0.0", "name": "FIX existing", "slug": "fix-existing",
            "user": "NUM-USR-000001", "workspace": "NUM-WS-000001",
            "role": "owner", "membership_status": status,
        }, sort_keys=False),
        encoding="utf-8",
    )
    before = _snapshot(root)
    manifest_before = (root / "numeria.yaml").read_bytes()

    result = runner.invoke(app, [*BOOTSTRAP, "--path", str(root)])

    assert result.exit_code == 1
    assert "canon_access_already_bootstrapped" in result.stdout
    assert _snapshot(root) == before
    assert (root / "numeria.yaml").read_bytes() == manifest_before


def test_second_bootstrap_is_refused(tmp_path: Path) -> None:
    root = _fresh(tmp_path)
    _bootstrap_json(root)
    before = _snapshot(root)
    result = runner.invoke(app, [*BOOTSTRAP, "--path", str(root)])
    assert result.exit_code == 1
    assert "canon_access_already_bootstrapped" in result.stdout
    assert _snapshot(root) == before


def test_other_writes_stay_refused_before_setup(tmp_path: Path) -> None:
    root = _fresh(tmp_path)
    before = _snapshot(root)
    user = runner.invoke(app, ["user", "create", "x@example.com", "--display-name", "FIX X", "--path", str(root)])
    workspace = runner.invoke(app, ["workspace", "create", "FIX WS", "--owner-id", "x@example.com", "--path", str(root)])
    for result in (user, workspace):
        assert result.exit_code == 1
        assert "canon_access_not_configured" in result.stdout
    assert _snapshot(root) == before


def _cli(root: Path, crash_at: str | None = None, **popen) -> subprocess.Popen:
    env = dict(os.environ)
    env.pop(CRASH_ENV, None)
    env.pop("ANTHROPIC_API_KEY", None)
    if crash_at:
        env[CRASH_ENV] = crash_at
    env["PYTHONPATH"] = os.pathsep.join(p for p in sys.path if p)
    code = "import sys; from numeria_forge.cli import app; sys.argv = ['forge', *sys.argv[1:]]; app()"
    return subprocess.Popen(
        [sys.executable, "-c", code, *BOOTSTRAP, "--path", str(root)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, **popen,
    )


@pytest.mark.parametrize("point", ["journal-pending", "applied-1", "applied-mid", "applied-last"])
def test_crash_before_the_complete_marker_leaves_nothing(tmp_path: Path, point: str) -> None:
    root = _fresh(tmp_path)
    process = _cli(root, crash_at=point)
    process.communicate(timeout=120)
    assert process.returncode == -signal.SIGKILL

    recover_incomplete_writes(root / "knowledge")
    assert _counts(root) == (0, 0, 0)
    # And a fresh install can still be bootstrapped afterwards.
    _bootstrap_json(root)
    assert _counts(root) == (1, 1, 1)


@pytest.mark.parametrize("point", ["complete-renamed", "cleanup-mid"])
def test_crash_after_the_complete_marker_keeps_all_three(tmp_path: Path, point: str) -> None:
    root = _fresh(tmp_path)
    process = _cli(root, crash_at=point)
    process.communicate(timeout=120)
    assert process.returncode == -signal.SIGKILL

    recover_incomplete_writes(root / "knowledge")
    assert _counts(root) == (1, 1, 1)


def test_two_simultaneous_bootstraps_only_one_succeeds(tmp_path: Path) -> None:
    root = _fresh(tmp_path)
    first, second = _cli(root), _cli(root)
    outputs = [p.communicate(timeout=120) for p in (first, second)]
    codes = sorted(p.returncode for p in (first, second))
    assert codes == [0, 1], outputs
    assert any("canon_access_already_bootstrapped" in out for out, _ in outputs), outputs
    assert _counts(root) == (1, 1, 1)


def test_the_membership_check_is_repeated_under_the_write_lock(tmp_path: Path) -> None:
    """Deterministic companion to the race test: the CLI's early check is
    only a fast path; CanonWrite itself refuses a fresh bootstrap once a
    membership exists, while holding the lock."""

    from numeria_forge.canon_access import CanonAccessAlreadyBootstrapped
    from numeria_forge.integrity import CanonWrite

    root = _fresh(tmp_path)
    _bootstrap_json(root)
    before = _snapshot(root)
    with pytest.raises(CanonAccessAlreadyBootstrapped):
        with CanonWrite(root / "knowledge", setup_fresh_bootstrap=True):
            pass
    assert _snapshot(root) == before


# ---------------------------------------------------------------- fail closed
# Review blocker (21:57): Path.exists()/glob() hide scan errors, so an
# unreadable memberships folder used to look empty and allow a bootstrap.


def _existing_membership(root: Path) -> Path:
    directory = root / "knowledge" / "memberships" / "fix-existing"
    directory.mkdir(parents=True)
    (directory / "entity.yaml").write_text(
        yaml.safe_dump({
            "id": "NUM-MEM-000001", "type": "WorkspaceMembership", "status": "CANON",
            "version": "1.0.0", "name": "FIX existing", "slug": "fix-existing",
            "user": "NUM-USR-000001", "workspace": "NUM-WS-000001",
            "role": "owner", "membership_status": "active",
        }, sort_keys=False),
        encoding="utf-8",
    )
    return directory


_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


def _assert_refused_unchanged(root: Path, locked: Path) -> None:
    from numeria_forge.canon_access import (
        CanonAccessNotConfigured,
        inspect_canon_access,
        require_fresh_bootstrap_allowed,
    )
    from numeria_forge.integrity import CanonWrite

    before = _snapshot(root)
    manifest_before = (root / "numeria.yaml").read_bytes()
    mode = locked.stat().st_mode
    locked.chmod(0)
    try:
        with pytest.raises(CanonAccessNotConfigured):
            require_fresh_bootstrap_allowed(root / "knowledge")
        with pytest.raises(CanonAccessNotConfigured):
            with CanonWrite(root / "knowledge", setup_fresh_bootstrap=True):
                pass
        result = runner.invoke(app, [*BOOTSTRAP, "--path", str(root)])
        report = inspect_canon_access(root / "knowledge")
    finally:
        locked.chmod(mode)

    assert result.exit_code == 1, result.stdout
    assert "canon_access_not_configured" in result.stdout
    assert "could not" in result.stdout
    assert not report.ready
    assert any("could not read Canon access records" in issue for issue in report.issues)
    assert _snapshot(root) == before
    assert (root / "numeria.yaml").read_bytes() == manifest_before


@pytest.mark.skipif(_ROOT, reason="root ignores directory permissions")
def test_unreadable_memberships_folder_refuses_bootstrap(tmp_path: Path) -> None:
    root = _fresh(tmp_path)
    _existing_membership(root)
    _assert_refused_unchanged(root, root / "knowledge" / "memberships")


@pytest.mark.skipif(_ROOT, reason="root ignores directory permissions")
def test_unreadable_membership_record_folder_refuses_bootstrap(tmp_path: Path) -> None:
    root = _fresh(tmp_path)
    record = _existing_membership(root)
    _assert_refused_unchanged(root, record)


def test_a_scan_error_refuses_bootstrap_even_as_root(tmp_path: Path, monkeypatch) -> None:
    """Portable version: any listing error fails closed, whoever runs it."""

    from numeria_forge import canon_access

    root = _fresh(tmp_path)
    _existing_membership(root)
    before = _snapshot(root)
    real_scandir = os.scandir

    def failing_scandir(path):
        if Path(path).name == "memberships":
            raise PermissionError(13, "Permission denied", str(path))
        return real_scandir(path)

    monkeypatch.setattr(canon_access.os, "scandir", failing_scandir)
    result = runner.invoke(app, [*BOOTSTRAP, "--path", str(root)])
    monkeypatch.undo()

    assert result.exit_code == 1, result.stdout
    assert "canon_access_not_configured" in result.stdout
    assert _snapshot(root) == before


def test_a_missing_memberships_folder_still_counts_as_empty(tmp_path: Path) -> None:
    root = _fresh(tmp_path)
    assert not (root / "knowledge" / "memberships").exists()
    _bootstrap_json(root)
    assert _counts(root) == (1, 1, 1)


@pytest.mark.parametrize("kind", ["directory", "fifo"])
def test_a_non_regular_entity_yaml_refuses_bootstrap(tmp_path: Path, kind: str) -> None:
    """Review blocker (2026-12-19 16:22): an `entity.yaml` that exists but
    isn't a regular file used to be skipped, so a membership record could
    be missed. It must refuse instead, changing nothing."""

    from numeria_forge.canon_access import (
        CanonAccessNotConfigured,
        inspect_canon_access,
        require_fresh_bootstrap_allowed,
    )
    from numeria_forge.integrity import CanonWrite

    if kind == "fifo" and not hasattr(os, "mkfifo"):
        pytest.skip("no FIFOs on this platform")
    root = _fresh(tmp_path)
    record = root / "knowledge" / "memberships" / "fix-odd"
    record.mkdir(parents=True)
    odd = record / "entity.yaml"
    if kind == "directory":
        odd.mkdir()
    else:
        os.mkfifo(odd)
    before = _snapshot_skipping_special(root)
    manifest_before = (root / "numeria.yaml").read_bytes()

    with pytest.raises(CanonAccessNotConfigured, match="not a regular file"):
        require_fresh_bootstrap_allowed(root / "knowledge")
    with pytest.raises(CanonAccessNotConfigured):
        with CanonWrite(root / "knowledge", setup_fresh_bootstrap=True):
            pass
    result = runner.invoke(app, [*BOOTSTRAP, "--path", str(root)])
    report = inspect_canon_access(root / "knowledge")

    assert result.exit_code == 1, result.stdout
    assert "canon_access_not_configured" in result.stdout
    assert "not a regular file" in result.stdout
    assert not report.ready
    assert _counts_skipping_special(root) == (0, 0, 0)
    assert _snapshot_skipping_special(root) == before
    assert (root / "numeria.yaml").read_bytes() == manifest_before
    assert odd.exists() and not odd.is_file()


def _regular_files(root: Path):
    for folder in (root / "knowledge", root / "canon-integrity"):
        if not folder.exists():
            continue
        for path in folder.rglob("*"):
            # Symlinks are never followed, so a link to an outside file
            # isn't counted as a Canon record.
            if not path.is_symlink() and path.is_file() and path.name != ".write.lock":
                yield path


def _snapshot_skipping_special(root: Path) -> dict[str, bytes]:
    # A FIFO isn't a regular file, so is_file() skips it and nothing blocks.
    snapshot = {str(p.relative_to(root)): p.read_bytes() for p in _regular_files(root)}
    snapshot["<tree>"] = "\n".join(
        sorted(str(p.relative_to(root)) for p in (root / "knowledge").rglob("*"))
    ).encode()
    return snapshot


def _counts_skipping_special(root: Path) -> tuple[int, int, int]:
    counts = {"Workspace": 0, "User": 0, "WorkspaceMembership": 0}
    for path in _regular_files(root):
        if path.name == "entity.yaml":
            kind = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("type")
            if kind in counts:
                counts[kind] += 1
    return tuple(counts.values())


@pytest.mark.parametrize(
    "case",
    [
        "dangling-entity-yaml",
        "live-entity-yaml",
        "dangling-record-folder",
        "dangling-memberships-folder",
    ],
)
def test_a_symlink_in_access_records_refuses_bootstrap(tmp_path: Path, case: str) -> None:
    """Review blocker (2026-12-19 21:44): os.stat followed symlinks, so a
    dangling `entity.yaml` symlink looked missing and was skipped. Every
    symlink in the access-record scan now refuses, changing nothing."""

    from numeria_forge.canon_access import (
        CanonAccessNotConfigured,
        inspect_canon_access,
        require_fresh_bootstrap_allowed,
    )
    from numeria_forge.integrity import CanonWrite

    root = _fresh(tmp_path)
    knowledge = root / "knowledge"
    gone = tmp_path / "fix-target-that-does-not-exist"
    if case == "dangling-entity-yaml":
        record = knowledge / "memberships" / "fix-link"
        record.mkdir(parents=True)
        (record / "entity.yaml").symlink_to(gone / "entity.yaml")
    elif case == "live-entity-yaml":
        target = tmp_path / "fix-outside.yaml"
        target.write_text("id: NUM-MEM-000009\ntype: WorkspaceMembership\n", encoding="utf-8")
        record = knowledge / "memberships" / "fix-link"
        record.mkdir(parents=True)
        (record / "entity.yaml").symlink_to(target)
    elif case == "dangling-record-folder":
        (knowledge / "memberships").mkdir(parents=True)
        (knowledge / "memberships" / "fix-link").symlink_to(gone)
    else:
        (knowledge / "memberships").symlink_to(gone)

    before = _snapshot_skipping_special(root)
    manifest_before = (root / "numeria.yaml").read_bytes()

    with pytest.raises(CanonAccessNotConfigured, match="symlink"):
        require_fresh_bootstrap_allowed(knowledge)
    with pytest.raises(CanonAccessNotConfigured):
        with CanonWrite(knowledge, setup_fresh_bootstrap=True):
            pass
    result = runner.invoke(app, [*BOOTSTRAP, "--path", str(root)])
    report = inspect_canon_access(knowledge)

    assert result.exit_code == 1, result.stdout
    assert "canon_access_not_configured" in result.stdout
    assert "symlink" in result.stdout
    assert not report.ready
    assert _snapshot_skipping_special(root) == before
    assert (root / "numeria.yaml").read_bytes() == manifest_before
    assert _counts_skipping_special(root) == (0, 0, 0)
