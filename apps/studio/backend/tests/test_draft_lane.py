"""Studio Draft Lane, Release 1 backend (§4-§5, D10-D12). Synthetic root only.

Covers sync (never touching Canon, idempotent, conflicts, size),
access by account and workspace, promotion (all-or-nothing, labelled
ledger rows, idempotent across processes, lost-record fallbacks, edit
conflicts, crash recovery), the outcome endpoint, the D11 gate on the
direct endpoints, and that draft text never reaches the logs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import multiprocessing
import os
import signal
import subprocess
import sys
import textwrap
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import synthetic_foundation as fx
from app.main import app
from numeria_forge.integrity.ledger import read_ledger

WS = fx.FIX_WORKSPACE
SECRET = "Zanzibar-synthetic-secret-plot-text"


# -- helpers ---------------------------------------------------------------


@pytest.fixture(autouse=True)
def _seeded_ledger(synthetic_repo: Path) -> None:
    # A temporary root's ledger is seeded by its first CanonWrite; do that
    # up front so before/after comparisons see only the write under test.
    from numeria_forge.integrity import CanonWrite

    with CanonWrite(synthetic_repo / "knowledge"):
        pass


@pytest.fixture
def owner(synthetic_repo: Path, signed_in) -> TestClient:
    return signed_in(TestClient(app), fx.FIX_OWNER)


@pytest.fixture
def editor(synthetic_repo: Path, signed_in) -> TestClient:
    return signed_in(TestClient(app), fx.FIX_EDITOR)


@pytest.fixture
def viewer(synthetic_repo: Path, signed_in) -> TestClient:
    return signed_in(TestClient(app), fx.FIX_VIEWER)


@pytest.fixture
def outsider(synthetic_repo: Path, signed_in) -> TestClient:
    return signed_in(TestClient(app), fx.FIX_OUTSIDER, fx.FIX_OTHER_WORKSPACE)


def character(name: str = "FIX Draft Hero", summary: str = "A synthetic character drafted for tests.") -> dict:
    return {
        "name": name,
        "role": "FIX role",
        "summary": summary,
        "personality": [],
        "power": "FIX power",
        "educational_mission": "A synthetic educational mission.",
    }


def story_blueprint() -> dict:
    from app.services.story_architect_service import NARRATIVE_BEATS

    scene = {
        "title": "FIX Draft Scene",
        "narrative_purpose": "FIX purpose",
        "educational_purpose": "FIX purpose",
        "narrative_beat": NARRATIVE_BEATS[0],
        "summary": "A synthetic scene for the draft batch test.",
        "participants": ["NUM-CHR-000001"],
        "concepts": ["NUM-CON-000001"],
    }
    return {
        "title": "FIX Draft Story",
        "summary": "A synthetic story for the draft batch test.",
        "learning_goal": "A synthetic learning goal for the draft batch test.",
        "grade_band": "Early",
        "target_age_min": 5,
        "target_age_max": 7,
        "hero_id": "NUM-CHR-000001",
        "primary_concept_id": "NUM-CON-000001",
        "scenes": [scene, dict(scene, title="FIX Draft Scene Two")],
    }


def learning(objective: str = "FIX objective") -> dict:
    return {
        "mathematical_focus": "FIX focus",
        "learning_objective": objective,
        "misconception": "FIX misconception",
        "vocabulary": [{"term": "fix", "definition": "A synthetic definition."}],
    }


def new_id() -> str:
    return str(uuid.uuid4())


def new_key() -> str:
    return f"promote-{uuid.uuid4()}"


class Device:
    """A browser's device layer, reduced to what the server sees."""

    def __init__(self, client: TestClient, workspace: str = WS) -> None:
        self.client = client
        self.workspace = workspace
        self.device_id = f"device-{uuid.uuid4().hex[:8]}"
        self.revision = 0
        self.server_revision = 0

    def sync(self, draft_id: str, kind: str, content, *, title: str = "FIX draft", target=None, base=None):
        self.revision += 1
        sha = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
        body = {
            "kind": kind,
            "title": title,
            "content": content,
            "revision_key": {"device_id": self.device_id, "device_revision": self.revision, "content_sha256": sha},
            "base_server_revision": self.server_revision if base is None else base,
        }
        if target:
            body["target"] = target
        response = self.client.put(f"/api/workspaces/{self.workspace}/drafts/{draft_id}", json=body)
        if response.status_code == 200:
            self.server_revision = response.json()["server_revision"]
        return response, body

    def promote(self, draft_id: str, key: str, revision: int | None = None):
        return self.client.post(
            f"/api/workspaces/{self.workspace}/drafts/{draft_id}/promote",
            json={"key": key, "draft_revision": revision or self.server_revision},
        )


def canon_bytes(root: Path) -> dict[str, bytes]:
    out = {}
    for top in ("knowledge", "canon-integrity"):
        for path in sorted((root / top).rglob("*")):
            if path.is_file() and ".write.lock" not in path.name:
                out[path.relative_to(root).as_posix()] = path.read_bytes()
    return out


def key_rows(root: Path, key: str) -> list[str]:
    return sorted(r.canon_id for r in read_ledger(root).reservations_for_event(key))


def draft_folder(root: Path, user: str, draft_id: str, workspace: str = WS) -> Path:
    return root / "var" / "drafts" / user / workspace / draft_id


# -- sync --------------------------------------------------------------------


def test_sync_list_discard_and_restore_never_touch_canon(owner: TestClient, synthetic_repo: Path) -> None:
    before = canon_bytes(synthetic_repo)
    device = Device(owner)
    draft_id = new_id()
    for n in range(3):
        response, _ = device.sync(draft_id, "character", character(summary=f"Revision {n} of a synthetic draft."))
        assert response.status_code == 200, response.text
    assert owner.get(f"/api/workspaces/{WS}/drafts").json()[0]["id"] == draft_id
    assert owner.post(f"/api/workspaces/{WS}/drafts/{draft_id}/discard").status_code == 200
    assert owner.get(f"/api/workspaces/{WS}/drafts").json() == []
    assert owner.get(f"/api/workspaces/{WS}/drafts?discarded=true").json()[0]["id"] == draft_id
    assert owner.post(f"/api/workspaces/{WS}/drafts/{draft_id}/restore").status_code == 200
    # Error cases too.
    device.sync(draft_id, "character", {"x": "y" * 1_100_000})
    device.sync(draft_id, "character", character(), base=0)
    assert canon_bytes(synthetic_repo) == before
    stored = draft_folder(synthetic_repo, fx.FIX_OWNER, draft_id) / "draft.json"
    assert stored.is_file() and not list(stored.parent.glob("entity.yaml"))


def test_a_retried_sync_whose_response_was_lost_is_deduplicated(owner: TestClient) -> None:
    device = Device(owner)
    draft_id = new_id()
    first, body = device.sync(draft_id, "character", character())
    assert first.json() == {"server_revision": 1, "deduplicated": False}
    second, _ = device.sync(draft_id, "character", character(summary="A second synthetic revision."))
    assert second.json()["server_revision"] == 2
    # The first request again, unchanged: its base revision (0) is stale now.
    replay = owner.put(f"/api/workspaces/{WS}/drafts/{draft_id}", json=body)
    assert replay.status_code == 200, replay.text
    assert replay.json() == {"server_revision": 2, "deduplicated": True}
    drafts = owner.get(f"/api/workspaces/{WS}/drafts").json()
    assert [d["id"] for d in drafts] == [draft_id]


def test_a_retried_create_makes_no_second_draft(owner: TestClient) -> None:
    device = Device(owner)
    draft_id = new_id()
    _, body = device.sync(draft_id, "character", character())
    for _ in range(3):
        assert owner.put(f"/api/workspaces/{WS}/drafts/{draft_id}", json=body).status_code == 200
    assert len(owner.get(f"/api/workspaces/{WS}/drafts").json()) == 1


def test_a_new_revision_on_a_stale_base_is_a_sync_conflict(owner: TestClient) -> None:
    laptop, tablet = Device(owner), Device(owner)
    draft_id = new_id()
    laptop.sync(draft_id, "character", character())
    tablet.server_revision = laptop.server_revision
    laptop.sync(draft_id, "character", character(summary="Changed on the laptop, synthetic."))
    response, _ = tablet.sync(draft_id, "character", character(summary="Changed on the tablet, synthetic."))
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "sync_conflict"
    assert response.json()["detail"]["server_revision"] == 2


def test_an_oversized_draft_is_413_and_unknown_kinds_422(owner: TestClient) -> None:
    device = Device(owner)
    response, _ = device.sync(new_id(), "character", {"text": "y" * 1_100_000})
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "draft_too_large"
    response, _ = device.sync(new_id(), "spaceship", {})
    assert response.status_code == 422


def _sync_in_child(args) -> int:
    root, user, draft_id, key_index = args
    os.environ["NUMERIA_CANON_ROOT"] = root
    from app.services.draft_store import DraftError, draft_store

    try:
        draft_store.sync(
            user,
            WS,
            draft_id,
            kind="character",
            title="FIX",
            content={"n": key_index},
            revision_key={"device_id": f"p{key_index}", "device_revision": 1, "content_sha256": str(key_index)},
            base_server_revision=1,
            target=None,
        )
        return 200
    except DraftError as error:
        return error.status


def test_concurrent_syncs_from_several_processes_lose_no_revision(owner: TestClient, synthetic_repo: Path) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "character", character())
    with multiprocessing.get_context("fork").Pool(6) as pool:
        statuses = pool.map(_sync_in_child, [(str(synthetic_repo), fx.FIX_OWNER, draft_id, i) for i in range(6)])
    # All six built on revision 1: exactly one is applied, the rest conflict.
    assert sorted(statuses) == [200, 409, 409, 409, 409, 409]
    assert owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}").json()["server_revision"] == 2


def test_signed_out_requests_get_401(synthetic_repo: Path) -> None:
    client = TestClient(app)
    assert client.get(f"/api/workspaces/{WS}/drafts").status_code == 401
    assert client.put(f"/api/workspaces/{WS}/drafts/{new_id()}", json={}).status_code == 401


# -- access (D10, §4.11) -------------------------------------------------------


def test_lists_show_only_the_users_own_drafts(owner: TestClient, editor: TestClient) -> None:
    Device(owner).sync(new_id(), "character", character())
    Device(owner).sync(new_id(), "character", character())
    assert len(owner.get(f"/api/workspaces/{WS}/drafts").json()) == 2
    assert editor.get(f"/api/workspaces/{WS}/drafts").json() == []


def test_another_users_draft_is_indistinguishable_from_a_missing_one(owner: TestClient, editor: TestClient) -> None:
    owners = Device(owner)
    draft_id = new_id()
    _, body = owners.sync(draft_id, "character", character())
    missing = new_id()
    key = new_key()
    for target in (draft_id, missing):
        responses = [
            editor.get(f"/api/workspaces/{WS}/drafts/{target}"),
            editor.post(f"/api/workspaces/{WS}/drafts/{target}/discard"),
            editor.post(f"/api/workspaces/{WS}/drafts/{target}/restore"),
            editor.post(f"/api/workspaces/{WS}/drafts/{target}/promote", json={"key": key, "draft_revision": 1}),
            editor.get(f"/api/workspaces/{WS}/drafts/{target}/promotions/{key}"),
        ]
        for response in responses:
            assert response.status_code == 404, response.text
            assert response.json() == {"detail": {"code": "not_found", "message": "Not found."}}
    # A sync to that ID writes the editor's *own* draft, never the owner's.
    assert editor.put(f"/api/workspaces/{WS}/drafts/{draft_id}", json=body).status_code == 200
    assert owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}").json()["server_revision"] == 1
    assert owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}").json()["content"] == character()


def test_a_non_member_workspace_is_404(outsider: TestClient, owner: TestClient) -> None:
    draft_id = new_id()
    Device(owner).sync(draft_id, "character", character())
    for response in (
        outsider.get(f"/api/workspaces/{WS}/drafts"),
        outsider.get(f"/api/workspaces/{WS}/drafts/{draft_id}"),
        outsider.put(f"/api/workspaces/{WS}/drafts/{draft_id}", json={}),
    ):
        assert response.status_code == 404
    # Their own workspace works.
    assert outsider.get(f"/api/workspaces/{fx.FIX_OTHER_WORKSPACE}/drafts").json() == []


def test_drafts_are_scoped_to_the_workspace(owner: TestClient, synthetic_repo: Path) -> None:
    Device(owner).sync(new_id(), "character", character())
    # The owner isn't a member of the other workspace: 404, not an empty list.
    assert owner.get(f"/api/workspaces/{fx.FIX_OTHER_WORKSPACE}/drafts").status_code == 404


def test_a_viewer_can_draft_but_not_promote(viewer: TestClient, synthetic_repo: Path) -> None:
    device = Device(viewer)
    draft_id = new_id()
    response, _ = device.sync(draft_id, "character", character())
    assert response.status_code == 200
    before = canon_bytes(synthetic_repo)
    promoted = device.promote(draft_id, new_key())
    assert promoted.status_code == 403
    assert promoted.json()["detail"]["code"] == "permission_denied"  # A1 guard (was D12)
    assert canon_bytes(synthetic_repo) == before


# -- promotion -----------------------------------------------------------------


def test_promotion_creates_the_record_with_labelled_ledger_rows(owner: TestClient, synthetic_repo: Path) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "character", character("FIX Promoted Hero"))
    key = new_key()
    response = device.promote(draft_id, key)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["state"] == "committed" and body["replayed"] is False
    [character_id] = body["canon_ids"]
    assert key_rows(synthetic_repo, key) == [character_id]
    path = synthetic_repo / body["result"]["path"]
    assert path.is_file() and "FIX Promoted Hero" in path.read_text()
    # It's no longer listed as an unpublished draft.
    assert owner.get(f"/api/workspaces/{WS}/drafts").json() == []
    # The same request again: the original result, nothing new written.
    before = canon_bytes(synthetic_repo)
    again = device.promote(draft_id, key)
    assert again.status_code == 200 and again.json()["canon_ids"] == [character_id]
    assert again.json()["replayed"] is True
    assert canon_bytes(synthetic_repo) == before
    # A different key: already promoted.
    other = device.promote(draft_id, new_key())
    assert other.status_code == 409 and other.json()["detail"]["code"] == "draft_already_promoted"
    # Syncing it further is refused.
    response, _ = device.sync(draft_id, "character", character())
    assert response.json()["detail"]["code"] == "draft_promoted"


def test_a_story_architect_batch_is_one_transaction_under_one_label(owner: TestClient, synthetic_repo: Path) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "story-blueprint", story_blueprint())
    key = new_key()
    response = device.promote(draft_id, key)
    assert response.status_code == 200, response.text
    ids = response.json()["canon_ids"]
    assert len(ids) >= 6  # book, objective, two scenes and their relationships
    assert key_rows(synthetic_repo, key) == sorted(ids)
    for record in response.json()["records"]:
        assert (synthetic_repo / record["path"]).is_file()


def test_a_rejected_promotion_leaves_the_ledger_and_canon_unchanged(owner: TestClient, synthetic_repo: Path) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "character", {"name": "X"})  # incomplete
    before = canon_bytes(synthetic_repo)
    key = new_key()
    response = device.promote(draft_id, key)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "draft_invalid" and detail["diagnostics"]
    assert detail["promotion"] == {"state": "failed", "key": key, "reserved": False}
    assert canon_bytes(synthetic_repo) == before
    assert owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}").json()["content"] == {"name": "X"}
    # Fix it and promote with a new key.
    device.sync(draft_id, "character", character())
    assert device.promote(draft_id, new_key()).status_code == 200


def test_a_canon_integrity_rejection_maps_like_the_direct_endpoint(owner: TestClient, synthetic_repo: Path, monkeypatch) -> None:
    from numeria_forge.integrity import CanonWriteRejected
    from app.services import creator_service

    def reject(*args, **kwargs):
        raise CanonWriteRejected("Canon write rejected: synthetic finding")

    monkeypatch.setattr(creator_service.character_creator_service, "publish", reject)
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "character", character())
    before = canon_bytes(synthetic_repo)
    response = device.promote(draft_id, new_key())
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "canon_write_rejected"
    assert response.json()["detail"]["message"] == "Canon write rejected: synthetic finding"
    assert canon_bytes(synthetic_repo) == before


def test_a_failure_after_the_reservation_restores_files_and_burns_the_ids(
    owner: TestClient, synthetic_repo: Path, monkeypatch
) -> None:
    import numeria_forge.integrity.writer as writer

    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "story-blueprint", story_blueprint())
    before = {k: v for k, v in canon_bytes(synthetic_repo).items() if k.startswith("knowledge/")}
    real_replace = writer.os.replace
    calls = {"n": 0}

    def flaky(src, dst):
        # Fail the second Canon file rename: after the ledger append.
        if "/knowledge/" in str(dst):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("disk full (simulated)")
        return real_replace(src, dst)

    monkeypatch.setattr(writer.os, "replace", flaky)
    key = new_key()
    response = device.promote(draft_id, key)
    monkeypatch.setattr(writer.os, "replace", real_replace)
    assert response.status_code == 500, response.text
    assert response.json()["detail"]["promotion"] == {"state": "failed", "key": key, "reserved": True}
    assert {k: v for k, v in canon_bytes(synthetic_repo).items() if k.startswith("knowledge/")} == before
    burned = key_rows(synthetic_repo, key)
    assert burned  # reserved, unused, never reissued
    outcome = owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}").json()
    assert outcome["state"] == "failed" and outcome["reserved"] is True
    # A new key succeeds, with new IDs.
    retry = device.promote(draft_id, new_key())
    assert retry.status_code == 200
    assert not set(retry.json()["canon_ids"]) & set(burned)


def _promote_in_child(args):
    root, draft_id, key = args
    os.environ["NUMERIA_CANON_ROOT"] = root
    from app.services.draft_promotion import draft_promotion
    from app.services.draft_store import DraftError

    try:
        return 200, draft_promotion.promote(fx.FIX_OWNER, WS, draft_id, key=key, draft_revision=1)["canon_ids"]
    except DraftError as error:
        return error.status, error.code


@pytest.mark.parametrize("kind", ["character", "story-blueprint"])
def test_simultaneous_requests_with_the_same_key_make_one_transaction(
    owner: TestClient, synthetic_repo: Path, kind: str
) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, kind, character() if kind == "character" else story_blueprint())
    key = new_key()
    with multiprocessing.get_context("fork").Pool(4) as pool:
        results = pool.map(_promote_in_child, [(str(synthetic_repo), draft_id, key)] * 4)
    assert {status for status, _ in results} == {200}
    assert len({tuple(ids) for _, ids in results}) == 1
    assert key_rows(synthetic_repo, key) == sorted(results[0][1])


def test_a_concurrent_promotion_with_another_key_is_in_progress(owner: TestClient, synthetic_repo: Path) -> None:
    from app.services.draft_store import file_lock, write_json

    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "character", character())
    folder = draft_folder(synthetic_repo, fx.FIX_OWNER, draft_id)
    first = new_key()
    with file_lock(folder / ".promote.lock"):
        write_json(folder / "promotion.json", {"key": first, "state": "started"})
        response = device.promote(draft_id, new_key())
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "promotion_in_progress"
        outcome = owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{first}").json()
        assert outcome["state"] == "in_progress"


def test_create_record_lost_retry_is_refused_by_the_ledger_guard_and_resolves_committed(
    owner: TestClient, synthetic_repo: Path
) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "story-blueprint", story_blueprint())
    key = new_key()
    ids = device.promote(draft_id, key).json()["canon_ids"]
    (draft_folder(synthetic_repo, fx.FIX_OWNER, draft_id) / "promotion.json").unlink()
    before = canon_bytes(synthetic_repo)
    retry = device.promote(draft_id, key)
    assert retry.status_code == 200, retry.text
    assert sorted(retry.json()["canon_ids"]) == sorted(ids)
    assert canon_bytes(synthetic_repo) == before


# -- edit drafts ---------------------------------------------------------------


def _edit_target(client: TestClient, canon_id: str = "NUM-SCN-000001") -> dict:
    response = client.get(f"/api/workspaces/{WS}/drafts/base", params={"canon_id": canon_id})
    assert response.status_code == 200, response.text
    return response.json()


def _scene_text(root: Path) -> str:
    return (root / "knowledge" / "scenes" / "NUM-SCN-000001-fix-opening" / "entity.yaml").read_text()


def test_an_edit_draft_promotes_and_a_retry_never_reapplies(owner: TestClient, synthetic_repo: Path) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "learning-block", learning("FIX first objective"), target=_edit_target(owner))
    key = new_key()
    response = device.promote(draft_id, key)
    assert response.status_code == 200, response.text
    assert key_rows(synthetic_repo, key) == []  # edits reserve nothing
    assert "FIX first objective" in _scene_text(synthetic_repo)

    # The record is edited again by other means.
    other = Device(owner)
    other_id = new_id()
    other.sync(other_id, "learning-block", learning("FIX second objective"), target=_edit_target(owner))
    assert other.promote(other_id, new_key()).status_code == 200
    after_second = _scene_text(synthetic_repo)

    # Record present: the stored result, nothing re-applied.
    again = device.promote(draft_id, key)
    assert again.status_code == 200 and again.json()["replayed"] is True
    assert _scene_text(synthetic_repo) == after_second
    # A new key for the promoted draft is refused.
    assert device.promote(draft_id, new_key()).status_code == 409


def test_an_edit_whose_record_was_lost_resolves_by_hash(owner: TestClient, synthetic_repo: Path) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "learning-block", learning("FIX lost-record objective"), target=_edit_target(owner))
    key = new_key()
    assert device.promote(draft_id, key).status_code == 200
    record = draft_folder(synthetic_repo, fx.FIX_OWNER, draft_id) / "promotion.json"
    record.unlink()
    # Still the expected result: committed.
    retry = device.promote(draft_id, key)
    assert retry.status_code == 200 and retry.json()["replayed"] is True

    # Lost again, and the record has been edited since: unresolved, never replayed.
    record.unlink()
    other = Device(owner)
    other_id = new_id()
    other.sync(other_id, "learning-block", learning("FIX later objective"), target=_edit_target(owner))
    assert other.promote(other_id, new_key()).status_code == 200
    edited = _scene_text(synthetic_repo)
    unresolved = device.promote(draft_id, key)
    assert unresolved.status_code == 409
    assert unresolved.json()["detail"]["code"] == "needs_review"
    assert _scene_text(synthetic_repo) == edited


def test_an_edit_draft_is_refused_if_the_record_changed_since_it_started(owner: TestClient, synthetic_repo: Path) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "scene-context", {"field": "draft", "value": f"FIX text {SECRET}"}, target=_edit_target(owner))
    other = Device(owner)
    other_id = new_id()
    other.sync(other_id, "learning-block", learning("FIX intervening edit"), target=_edit_target(owner))
    assert other.promote(other_id, new_key()).status_code == 200
    before = canon_bytes(synthetic_repo)
    response = device.promote(draft_id, new_key())
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "edit_conflict"
    assert response.json()["detail"]["target"] == "NUM-SCN-000001"
    assert canon_bytes(synthetic_repo) == before
    assert owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}").json()["content"]["value"].endswith(SECRET)


def test_a_scene_context_draft_promotes(owner: TestClient, synthetic_repo: Path) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "scene-context", {"field": "draft", "value": "FIX scene prose."}, target=_edit_target(owner))
    response = device.promote(draft_id, new_key())
    assert response.status_code == 200, response.text
    assert "FIX scene prose." in _scene_text(synthetic_repo)


def test_a_scene_draft_promotes(owner: TestClient, synthetic_repo: Path) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(
        draft_id,
        "scene",
        {"name": "FIX Drafted Scene", "summary": "A synthetic scene drafted for tests.", "participants": [], "concepts": []},
    )
    response = device.promote(draft_id, new_key())
    assert response.status_code == 200, response.text
    assert response.json()["canon_ids"][0].startswith("NUM-SCN-")


# -- outcome endpoint --------------------------------------------------------------


def test_outcome_reports_not_started_and_committed(owner: TestClient) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "character", character())
    key = new_key()
    assert owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}").json() == {
        "state": "not_started",
        "key": key,
    }
    device.promote(draft_id, key)
    assert owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}").json()["state"] == "committed"


CRASH_CHILD = textwrap.dedent(
    """
    import os, sys
    os.environ["NUMERIA_CANON_ROOT"] = sys.argv[1]
    sys.path.insert(0, sys.argv[4])
    from app.services.draft_promotion import draft_promotion
    draft_promotion.promote("NUM-USR-000001", "NUM-WS-000001", sys.argv[2], key=sys.argv[3], draft_revision=1)
    print("completed")
    """
)


@pytest.mark.parametrize("point,expected", [("applied-last", "failed"), ("complete-marked", "committed")])
def test_a_crash_between_the_canon_commit_and_the_outcome(
    owner: TestClient, synthetic_repo: Path, tmp_path: Path, point: str, expected: str
) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "story-blueprint", story_blueprint())
    knowledge_before = {k: v for k, v in canon_bytes(synthetic_repo).items() if k.startswith("knowledge/")}
    key = new_key()
    script = tmp_path / "crash_child.py"
    script.write_text(CRASH_CHILD)
    backend = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, "NUMERIA_INTEGRITY_TEST_CRASH_AT": point}
    result = subprocess.run(
        [sys.executable, str(script), str(synthetic_repo), draft_id, key, backend],
        capture_output=True, text=True, env=env, cwd=backend, timeout=120,
    )
    assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr
    # Read-only outcome while the journal is still on disk.
    assert owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}").json()["state"] == "in_progress"
    # The same key again: recovery runs first, then the stored outcome.
    retry = device.promote(draft_id, key)
    outcome = owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}").json()
    assert outcome["state"] == expected
    knowledge_after = {k: v for k, v in canon_bytes(synthetic_repo).items() if k.startswith("knowledge/")}
    if expected == "failed":
        assert retry.status_code == 500
        assert knowledge_after == knowledge_before
        assert device.promote(draft_id, new_key()).status_code == 200
    else:
        assert retry.status_code == 200 and retry.json()["replayed"] is True
        assert sorted(retry.json()["canon_ids"]) == key_rows(synthetic_repo, key)


# -- D11: the five direct endpoints --------------------------------------------------


DIRECT = [
    ("post", "/api/creator/characters/publish", lambda: character("FIX Direct")),
    ("post", "/api/creator/scenes/publish", lambda: {"name": "FIX Direct Scene", "summary": "A synthetic direct scene.", "participants": [], "concepts": []}),
    ("post", "/api/story-architect/publish", story_blueprint),
    ("put", "/api/book-studio/scenes/NUM-SCN-000001/learning", lambda: learning("FIX direct")),
    ("post", "/api/scenes/NUM-SCN-000001/apply-context", lambda: {"field": "draft", "value": "FIX direct"}),
]


@pytest.mark.parametrize("method,path,payload", DIRECT)
def test_direct_endpoints_need_sign_in_and_canon_write(
    synthetic_repo: Path, signed_in, method: str, path: str, payload
) -> None:
    before = canon_bytes(synthetic_repo)
    # Canon Write Access Hardening A1: these five (formerly D11) endpoints
    # are on the single Canon write guard. Permission comes from the
    # governing workspace (D13), so a client's workspace header no longer
    # matters; an owner of another workspace only is refused.
    anonymous = TestClient(app)
    response = getattr(anonymous, method)(path, json=payload())
    assert response.status_code == 401 and response.json()["detail"]["code"] == "sign_in_required"
    viewer = signed_in(TestClient(app), fx.FIX_VIEWER)
    response = getattr(viewer, method)(path, json=payload())
    assert response.status_code == 403 and response.json()["detail"]["code"] == "permission_denied"
    other_workspace_owner = signed_in(TestClient(app), fx.FIX_OUTSIDER)
    response = getattr(other_workspace_owner, method)(path, json=payload())
    assert response.status_code == 403 and response.json()["detail"]["code"] == "permission_denied"
    assert canon_bytes(synthetic_repo) == before
    editor = signed_in(TestClient(app), fx.FIX_EDITOR)
    assert getattr(editor, method)(path, json=payload()).status_code in (200, 201)


# -- privacy (§4.12) ----------------------------------------------------------------


def test_draft_text_never_reaches_the_logs(owner: TestClient, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "character", character(summary=f"Synthetic summary {SECRET}."))
    device.sync(draft_id, "character", {"name": SECRET})
    device.promote(draft_id, new_key())  # fails validation
    device.sync(draft_id, "character", character(name=f"FIX {SECRET[:20]}", summary=f"Synthetic {SECRET}."))
    device.promote(draft_id, new_key())
    assert SECRET not in caplog.text
    assert SECRET[:20] not in caplog.text


# -- review fixes (2026-12-17 22:06) ------------------------------------------


EDIT_CRASH_CHILD = textwrap.dedent(
    """
    import os, sys
    os.environ["NUMERIA_CANON_ROOT"] = sys.argv[1]
    sys.path.insert(0, sys.argv[4])
    from app.services.draft_promotion import draft_promotion
    draft_promotion.promote("NUM-USR-000001", "NUM-WS-000001", sys.argv[2], key=sys.argv[3], draft_revision=1)
    """
)


@pytest.mark.parametrize(
    "kind,point,reserved",
    [
        ("story-blueprint", "journal-pending", False),  # killed before the ledger append
        ("story-blueprint", "applied-last", True),  # killed after it
        ("learning-block", "applied-last", False),  # an edit reserves nothing
    ],
)
def test_a_rolled_back_promotion_reports_reservations_from_the_ledger(
    owner: TestClient, synthetic_repo: Path, tmp_path: Path, kind: str, point: str, reserved: bool
) -> None:
    device = Device(owner)
    draft_id = new_id()
    if kind == "learning-block":
        device.sync(draft_id, kind, learning("FIX crashed edit"), target=_edit_target(owner))
    else:
        device.sync(draft_id, kind, story_blueprint())
    key = new_key()
    script = tmp_path / "edit_crash_child.py"
    script.write_text(EDIT_CRASH_CHILD)
    backend = str(Path(__file__).resolve().parents[1])
    result = subprocess.run(
        [sys.executable, str(script), str(synthetic_repo), draft_id, key, backend],
        capture_output=True, text=True, cwd=backend, timeout=120,
        env={**os.environ, "NUMERIA_INTEGRITY_TEST_CRASH_AT": point},
    )
    assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr
    retry = device.promote(draft_id, key)  # recovery runs first, then the stored outcome
    assert retry.status_code == 500
    assert retry.json()["detail"]["promotion"] == {"state": "failed", "key": key, "reserved": reserved}
    outcome = owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}").json()
    assert outcome["state"] == "failed" and outcome["reserved"] is reserved
    assert bool(key_rows(synthetic_repo, key)) is reserved


def test_an_unconfirmed_commit_is_reported_as_unknown_and_resolves_on_retry(
    owner: TestClient, synthetic_repo: Path, monkeypatch
) -> None:
    import numeria_forge.integrity.journal as journal_module

    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "story-blueprint", story_blueprint())
    key = new_key()
    real = journal_module.fsync_dir
    state = {"failed": False}

    def flaky(path):
        if not state["failed"] and any('"complete"' in p.read_text() for p in Path(path).glob("txn-*.json")):
            state["failed"] = True
            raise OSError(5, "Input/output error (simulated)")
        return real(path)

    monkeypatch.setattr(journal_module, "fsync_dir", flaky)
    first = device.promote(draft_id, key)
    monkeypatch.setattr(journal_module, "fsync_dir", real)
    assert first.status_code == 503, first.text
    detail = first.json()["detail"]
    assert detail["code"] == "promotion_outcome_unknown"
    assert detail["promotion"] == {"state": "in_progress", "key": key}
    # While the journal is on disk the outcome is "in progress", never "failed".
    assert owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}").json()["state"] == "in_progress"
    # The same key again: recovery finishes the commit, and the stored result comes back.
    retry = device.promote(draft_id, key)
    assert retry.status_code == 200, retry.text
    assert retry.json()["replayed"] is True
    assert sorted(retry.json()["canon_ids"]) == key_rows(synthetic_repo, key)
    for record in retry.json()["records"]:
        assert (synthetic_repo / record["path"]).is_file()


# -- review fix (2026-12-17 23:29): an unreadable ledger is "unknown", never "none" ----


def _ledger_unreadable(monkeypatch) -> None:
    """Patch only the ledger read. Callers pass a ``pytest.MonkeyPatch.context()``
    so undoing it never undoes the fixture's synthetic-root setting."""
    from numeria_forge.integrity.ledger import LedgerError
    from app.services import draft_promotion as promotion_module

    def unreadable(*args, **kwargs):
        raise LedgerError("ledger.tsv can't be read (simulated)")

    monkeypatch.setattr(promotion_module, "read_ledger", unreadable)


def test_outcome_with_an_unreadable_ledger_is_unavailable_not_not_started(owner: TestClient) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "story-blueprint", story_blueprint())
    key = new_key()
    with pytest.MonkeyPatch.context() as patch:
        _ledger_unreadable(patch)
        response = owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}")
    assert response.status_code == 503, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "outcome_unavailable"
    assert detail["promotion"] == {"state": "unknown", "key": key}


def test_a_failure_with_an_unreadable_ledger_reports_reserved_as_unknown(owner: TestClient) -> None:
    device = Device(owner)
    draft_id = new_id()
    device.sync(draft_id, "character", {"name": "X"})  # incomplete: a recorded failure
    key = new_key()
    with pytest.MonkeyPatch.context() as patch:
        _ledger_unreadable(patch)
        response = device.promote(draft_id, key)
        assert response.status_code == 422
        assert response.json()["detail"]["promotion"] == {"state": "failed", "key": key, "reserved": None}
        outcome = owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}").json()
        assert outcome["state"] == "failed" and outcome["reserved"] is None
    # Readable again: the ledger decides (nothing was reserved).
    outcome = owner.get(f"/api/workspaces/{WS}/drafts/{draft_id}/promotions/{key}").json()
    assert outcome["reserved"] is False
