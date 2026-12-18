"""Studio writes go through the shared Canon write path (canon-write-integrity).

Synthetic foundation only (see conftest.synthetic_repo).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from numeria_forge.integrity import writer as writer_module
from numeria_forge.integrity.ledger import read_ledger


@pytest.fixture(autouse=True)
def _use_synthetic_repo(synthetic_repo):
    return synthetic_repo


@pytest.fixture
def client(synthetic_repo: Path, signed_in) -> TestClient:
    # D11 (a): the Release 1 direct publish endpoints need a signed-in Canon writer.
    return signed_in(TestClient(app))


def _character_draft(name: str) -> dict:
    return {
        "name": name,
        "role": "FIX role",
        "summary": "A synthetic character for integrity tests.",
        "personality": [],
        "power": "FIX power",
        "educational_mission": "A synthetic educational mission.",
    }


def _all_files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and ".git/" not in p.as_posix() and ".write.lock" not in p.name
    }


def test_character_publish_allocates_and_reserves_its_id(client: TestClient, synthetic_repo: Path) -> None:
    response = client.post("/api/creator/characters/publish", json=_character_draft("FIX Second"))
    assert response.status_code == 201, response.text
    new_id = response.json()["id"]
    assert new_id == "NUM-CHR-000002"
    assert read_ledger(synthetic_repo).is_reserved(new_id)


def test_deleted_id_is_not_reused(client: TestClient, synthetic_repo: Path) -> None:
    first = client.post("/api/creator/characters/publish", json=_character_draft("FIX Temp")).json()["id"]
    folder = next((synthetic_repo / "knowledge" / "characters").glob(f"{first}-*"))
    for path in folder.iterdir():
        path.unlink()
    folder.rmdir()
    second = client.post("/api/creator/characters/publish", json=_character_draft("FIX After")).json()["id"]
    assert second != first


def test_invalid_relationship_writes_nothing(client: TestClient, synthetic_repo: Path) -> None:
    response = client.post(
        "/api/creator/relationships/publish",
        json={"type": "GUIDED_BY", "source": "NUM-CHR-000001", "target": "NUM-CHR-000001"},
    )
    # Self-links are refused by the creator's own validation; nothing is written.
    assert response.status_code in (400, 409, 422)
    ledger_file = synthetic_repo / "canon-integrity" / "ledger.tsv"
    assert not ledger_file.exists() or not read_ledger(synthetic_repo).is_reserved("NUM-REL-000007")
    assert not list((synthetic_repo / "knowledge" / "relationships").glob("NUM-REL-000007-*"))


def test_edit_of_an_ambiguous_id_is_refused_with_409(client: TestClient, synthetic_repo: Path) -> None:
    original = synthetic_repo / "knowledge" / "characters" / "NUM-CHR-000001-fix-hero" / "entity.yaml"
    copy = synthetic_repo / "knowledge" / "characters" / "NUM-CHR-000001-fix-hero-copy" / "entity.yaml"
    copy.parent.mkdir()
    copy.write_bytes(original.read_bytes())
    before = _all_files(synthetic_repo)

    response = client.post(
        "/api/characters/NUM-CHR-000001/identity",
        json={"field": "title", "value": "FIX title"},
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "ambiguous_id"
    assert _all_files(synthetic_repo) == before


def test_edit_is_refused_with_503_when_the_canon_scan_is_incomplete(
    client: TestClient, synthetic_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unreadable entity file might declare the same ID: fail closed."""

    unreadable = synthetic_repo / "knowledge" / "characters" / "NUM-CHR-000099-fix-unreadable" / "entity.yaml"
    unreadable.parent.mkdir()
    unreadable.write_text("id: NUM-CHR-000099\ntype: Character\nname: FIX Unreadable\n")
    before = _all_files(synthetic_repo)
    real_read_bytes = Path.read_bytes

    def read_bytes(self: Path) -> bytes:
        if self == unreadable:
            raise PermissionError(13, "Permission denied", str(self))
        return real_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    response = client.post(
        "/api/characters/NUM-CHR-000001/identity",
        json={"field": "title", "value": "FIX title"},
    )
    monkeypatch.undo()
    assert response.status_code == 503, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "canon_scan_incomplete"
    assert detail["paths"] == ["knowledge/characters/NUM-CHR-000099-fix-unreadable/entity.yaml"]
    assert _all_files(synthetic_repo) == before


def test_missing_ledger_outside_temp_returns_503(
    client: TestClient, synthetic_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(writer_module, "_is_temporary_root", lambda path: False)
    response = client.post("/api/creator/characters/publish", json=_character_draft("FIX Nope"))
    assert response.status_code == 503, response.text
    assert response.json()["detail"]["code"] == "canon_write_unavailable"
    assert not list((synthetic_repo / "knowledge" / "characters").glob("NUM-CHR-000002-*"))


def test_production_create_warns_when_the_book_already_has_one(client: TestClient) -> None:
    first = client.post("/api/production-studio/books/NUM-BOOK-000001/productions", json={})
    assert first.status_code == 200, first.text
    assert first.json()["warnings"] == []
    second = client.post("/api/production-studio/books/NUM-BOOK-000001/productions", json={})
    assert second.status_code == 200, second.text
    assert first.json()["id"] in second.json()["warnings"][0]


def test_relationship_publish_and_case_only_duplicate(client: TestClient, synthetic_repo: Path) -> None:
    second = client.post("/api/creator/characters/publish", json=_character_draft("FIX Guide")).json()["id"]
    created = client.post(
        "/api/creator/relationships/publish",
        json={"type": "GUIDED_BY", "source": "NUM-CHR-000001", "target": second},
    )
    assert created.status_code in (200, 201), created.text
    rel_id = created.json()["id"]
    assert read_ledger(synthetic_repo).is_reserved(rel_id)

    before = _all_files(synthetic_repo)
    duplicate = client.post(
        "/api/creator/relationships/publish",
        json={"type": "guided_by", "source": "NUM-CHR-000001", "target": second},
    )
    assert duplicate.status_code in (409, 422), duplicate.text
    assert _all_files(synthetic_repo) == before


def test_story_architect_publish_allocates_the_whole_batch(client: TestClient, synthetic_repo: Path) -> None:
    from app.services.story_architect_service import NARRATIVE_BEATS

    scene = {
        "title": "FIX Scene",
        "narrative_purpose": "FIX purpose",
        "educational_purpose": "FIX purpose",
        "narrative_beat": NARRATIVE_BEATS[0],
        "summary": "A synthetic scene for the batch test.",
        "participants": ["NUM-CHR-000001"],
        "concepts": ["NUM-CON-000001"],
    }
    request = {
        "title": "FIX Story",
        "summary": "A synthetic story for the batch test.",
        "learning_goal": "A synthetic learning goal for the batch test.",
        "grade_band": "Early",
        "target_age_min": 5,
        "target_age_max": 7,
        "hero_id": "NUM-CHR-000001",
        "primary_concept_id": "NUM-CON-000001",
        "scenes": [scene, dict(scene, title="FIX Scene Two")],
    }
    response = client.post("/api/story-architect/publish", json=request)
    assert response.status_code in (200, 201), response.text
    body = response.json()
    ledger = read_ledger(synthetic_repo)
    ids = [body["book_id"], body["learning_objective_id"], *body["scene_ids"], *body["relationship_ids"]]
    assert body["book_id"] == "NUM-BOOK-000002"
    assert body["scene_ids"] == ["NUM-SCN-000002", "NUM-SCN-000003"]
    assert all(ledger.is_reserved(i) for i in ids)
    assert ledger.duplicate_reservations() == {}


def test_voice_line_create_and_edit_go_through_the_shared_path(client: TestClient, synthetic_repo: Path) -> None:
    created = client.post(
        "/api/voice-authoring/voice-lines",
        json={"character_id": "NUM-CHR-000001", "script": "FIX line.", "fallback_text": "FIX line."},
    )
    assert created.status_code == 201, created.text
    voice_id = created.json()["id"]
    ledger = read_ledger(synthetic_repo)
    assert ledger.is_reserved(voice_id)
    assert any(r.namespace == "NUM-REL" and r.event != "auto-seed-temporary-root" for r in ledger.reservations)

    edited = client.patch(f"/api/voice-authoring/voice-lines/{voice_id}", json={"notes": "FIX note"})
    assert edited.status_code == 200, edited.text
    assert "FIX note" in next((synthetic_repo / "knowledge" / "voice").glob(f"{voice_id}-*/entity.yaml")).read_text()


def test_artwork_create_goes_through_the_shared_path(client: TestClient, synthetic_repo: Path) -> None:
    created = client.post(
        "/api/artwork-authoring/artwork",
        json={"character_id": "NUM-CHR-000001", "category": "turnaround", "source_prompt": "FIX prompt"},
    )
    assert created.status_code == 201, created.text
    artwork_id = created.json()["id"]
    assert read_ledger(synthetic_repo).is_reserved(artwork_id)
    assert list((synthetic_repo / "knowledge" / "relationships").glob("*-has_artwork-*"))
