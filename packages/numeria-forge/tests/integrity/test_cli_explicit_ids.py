"""Gap G1: `forge workspace/user/project create --id` goes through the allocator."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from numeria_forge.cli import app
from numeria_forge.integrity.ledger import read_ledger

from integrity_helpers import snapshot_bytes

runner = CliRunner()


def _init(tmp_path: Path) -> Path:
    result = runner.invoke(app, ["init", str(tmp_path / "repo")])
    assert result.exit_code == 0, result.output
    return tmp_path / "repo"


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
    assert runner.invoke(app, ["workspace", "create", "Main", "--owner-id", "o@example.com", "--id", "NUM-WS-000001", "--path", str(root)]).exit_code == 0
    before = snapshot_bytes(root)
    reused = runner.invoke(
        app, ["workspace", "create", "Other", "--owner-id", "o@example.com", "--id", "NUM-WS-000001", "--slug", "other", "--path", str(root)]
    )
    assert reused.exit_code == 1
    assert "already" in reused.output
    wrong = runner.invoke(
        app, ["workspace", "create", "Other", "--owner-id", "o@example.com", "--id", "NUM-PROJ-000009", "--path", str(root)]
    )
    assert wrong.exit_code == 1
    assert "Workspace IDs use NUM-WS" in wrong.output
    assert snapshot_bytes(root) == before
