"""D9: the backend recovers interrupted Canon writes when it starts (synthetic root only)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient


def test_startup_rolls_back_a_pending_journal(synthetic_repo: Path) -> None:
    from app.main import app
    from numeria_forge.integrity.journal import journal_directory, journal_files

    # A pending journal for a created file that was already renamed into place.
    target = synthetic_repo / "knowledge" / "characters" / "NUM-CHR-999999-ghost" / "entity.yaml"
    target.parent.mkdir(parents=True)
    content = b"id: NUM-CHR-999999\ntype: Character\nname: Ghost\n"
    target.write_bytes(content)
    import hashlib

    directory = journal_directory(synthetic_repo)
    (directory / "txn-test" / "new").mkdir(parents=True)
    (directory / "txn-test.json").write_text(
        json.dumps(
            {
                "version": 1,
                "transaction": "txn-test",
                "event": "promote-test",
                "status": "pending",
                "changes": [
                    {
                        "index": 0,
                        "kind": "create",
                        "path": str(target),
                        "existed": False,
                        "created_dirs": [str(target.parent)],
                        "new": "new/0",
                        "new_sha256": hashlib.sha256(content).hexdigest(),
                        "mode": 420,
                    }
                ],
            }
        )
    )
    with TestClient(app):
        pass
    assert not target.exists() and not target.parent.exists()
    assert journal_files(synthetic_repo) == []


def test_an_unrecoverable_journal_refuses_writes_with_503(synthetic_repo: Path, signed_in) -> None:
    from app.main import app
    from numeria_forge.integrity.journal import journal_directory

    directory = journal_directory(synthetic_repo)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "txn-bad.json").write_text("{not json")
    with TestClient(app) as client:  # start-up logs the problem and carries on
        signed_in(client)
        response = client.post(
            "/api/creator/characters/publish",
            json={
                "name": "Nobody",
                "role": "Explorer",
                "summary": "A synthetic test character.",
                "power": "Counting fast",
                "educational_mission": "Teaches synthetic counting.",
            },
        )
    assert response.status_code == 503, response.text
    assert response.json()["detail"]["code"] == "canon_write_unavailable"
