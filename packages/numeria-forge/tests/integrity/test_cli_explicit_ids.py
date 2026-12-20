"""Gap G1: `forge workspace/user/project create --id` goes through the allocator."""

from __future__ import annotations

from pathlib import Path

import yaml

from typer.testing import CliRunner

from numeria_forge.cli import app
from numeria_forge.integrity.ledger import read_ledger

from integrity_helpers import snapshot_bytes

runner = CliRunner()


def _init(tmp_path: Path) -> Path:
    result = runner.invoke(app, ["init", str(tmp_path / "repo")])
    assert result.exit_code == 0, result.output
    root = tmp_path / "repo"
    manifest = yaml.safe_load((root / "numeria.yaml").read_text(encoding="utf-8"))
    manifest["canon"] = {"governing_workspace": "NUM-WS-000001"}
    (root / "numeria.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    (root / "knowledge" / "workspaces" / "seed-workspace").mkdir(parents=True)
    (root / "knowledge" / "workspaces" / "seed-workspace" / "entity.yaml").write_text(
        "id: NUM-WS-000001\ntype: Workspace\nstatus: CANON\nversion: 1.0.0\nname: FIX Workspace\nslug: fix-workspace\nowner_id: NUM-USR-000001\n",
        encoding="utf-8",
    )
    (root / "knowledge" / "users" / "seed-owner").mkdir(parents=True)
    (root / "knowledge" / "users" / "seed-owner" / "entity.yaml").write_text(
        "id: NUM-USR-000001\ntype: User\nstatus: CANON\nversion: 1.0.0\nname: FIX Owner\nslug: fix-owner\nemail: owner@example.com\ndisplay_name: FIX Owner\naccount_status: active\n",
        encoding="utf-8",
    )
    (root / "knowledge" / "memberships" / "seed-owner").mkdir(parents=True)
    (root / "knowledge" / "memberships" / "seed-owner" / "entity.yaml").write_text(
        "id: NUM-MEM-000001\ntype: WorkspaceMembership\nstatus: CANON\nversion: 1.0.0\nname: FIX Owner membership\nslug: fix-owner\nuser: NUM-USR-000001\nworkspace: NUM-WS-000001\nrole: owner\nmembership_status: active\n",
        encoding="utf-8",
    )
    return root


def test_explicit_free_id_is_accepted_and_reserved(tmp_path: Path) -> None:
    root = _init(tmp_path)
    result = runner.invoke(
        app, ["workspace", "create", "Main", "--owner-id", "o@example.com", "--id", "NUM-WS-000040", "--path", str(root)]
    )
    assert result.exit_code == 0, result.output
    assert read_ledger(root).is_reserved("NUM-WS-000040")
    # The next allocated Workspace ID continues after it.
    result = runner.invoke(app, ["workspace", "create", "Second", "--owner-id", "o@example.com", "--path", str(root), "--json"])
    assert result.exit_code == 0, result.output
    assert "NUM-WS-000041" in result.output


def test_explicit_id_in_use_or_wrong_namespace_is_refused(tmp_path: Path) -> None:
    root = _init(tmp_path)
    assert runner.invoke(app, ["workspace", "create", "Main", "--owner-id", "o@example.com", "--id", "NUM-WS-000040", "--path", str(root)]).exit_code == 0
    before = snapshot_bytes(root)
    reused = runner.invoke(
        app, ["workspace", "create", "Other", "--owner-id", "o@example.com", "--id", "NUM-WS-000040", "--slug", "other", "--path", str(root)]
    )
    assert reused.exit_code == 1
    assert "already" in reused.output
    wrong = runner.invoke(
        app, ["workspace", "create", "Other", "--owner-id", "o@example.com", "--id", "NUM-PROJ-000009", "--path", str(root)]
    )
    assert wrong.exit_code == 1
    assert "Workspace IDs use NUM-WS" in wrong.output
    assert snapshot_bytes(root) == before
