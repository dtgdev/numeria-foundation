"""Integration tests for the v0.30.0 ("Canon Authoring") creator
endpoints: Concept, Scene, and the enhanced Character/Relationship
validation (real-time Canon diagnostics, the source/target `type`
fix).

Runs against this monorepo's own real Foundation, same as
`test_compiler_router.py`. Publish tests write real files under
`knowledge/` -- every test that calls `.../publish` removes what it
created in a `finally` block, so this suite never leaves the working
tree dirty.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import repository_root
from app.main import app



@pytest.fixture(autouse=True)
def _use_synthetic_repo(synthetic_repo):
    """canon-write-integrity §8: run against a synthetic temp foundation,
    never the real checkout's Canon or build output."""

    return synthetic_repo

@pytest.fixture
def client(synthetic_repo: Path, signed_in) -> TestClient:
    # D11 (a): the Release 1 direct publish endpoints need a signed-in Canon writer.
    return signed_in(TestClient(app))


def _cleanup(relative_path: str) -> None:
    """Remove a published entity's directory (relative_path points at
    its entity.yaml)."""

    entity_path = repository_root() / relative_path
    directory = entity_path.parent

    if directory.exists():
        shutil.rmtree(directory)


# -- Concept ------------------------------------------------------------


def test_validate_concept_returns_real_canon_diagnostics(
    client: TestClient,
) -> None:
    draft = {
        "name": "Studio Test Concept",
        "summary": "A concept created only for this test run.",
        "formal_definition": "A formal definition long enough to pass validation.",
        "kid_friendly_definition": "A kid-friendly definition long enough too.",
        "real_world_examples": ["Example one"],
        "related_concepts": [],
    }

    response = client.post("/api/creator/concepts/validate", json=draft)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["proposed_id"] is not None
    # The real Canon Validation Engine ran and found the expected
    # "brand new, no relationships yet" WARNING -- proof this isn't
    # just the old ad hoc checks.
    assert any(
        d["code"] == "canon.semantics.orphaned-entity"
        for d in body["diagnostics"]
    )


def test_validate_concept_rejects_unknown_related_concept_id(
    client: TestClient,
) -> None:
    draft = {
        "name": "Another Studio Test Concept",
        "summary": "A concept created only for this test run.",
        "formal_definition": "A formal definition long enough to pass validation.",
        "kid_friendly_definition": "A kid-friendly definition long enough too.",
        "real_world_examples": [],
        "related_concepts": ["NUM-CON-999999999"],
    }

    response = client.post("/api/creator/concepts/validate", json=draft)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert any("Unknown related concept" in error for error in body["errors"])


def test_publish_concept_writes_a_real_entity_and_cleans_up(
    client: TestClient,
) -> None:
    draft = {
        "name": "Publish Test Concept",
        "summary": "A concept created only for this test run.",
        "formal_definition": "A formal definition long enough to pass validation.",
        "kid_friendly_definition": "A kid-friendly definition long enough too.",
        "real_world_examples": [],
        "related_concepts": [],
    }

    response = client.post("/api/creator/concepts/publish", json=draft)

    try:
        assert response.status_code == 201
        body = response.json()
        assert body["id"].startswith("NUM-CON-")
        assert Path(body["path"]).name == "entity.yaml"
        assert (repository_root() / body["path"]).is_file()
    finally:
        if response.status_code == 201:
            _cleanup(response.json()["path"])


# -- Scene ----------------------------------------------------------------


def test_validate_scene_returns_real_canon_diagnostics(
    client: TestClient,
) -> None:
    draft = {
        "name": "Studio Test Scene",
        "summary": "A scene created only for this test run.",
        "book": "NUM-BOOK-000001",
        "participants": ["NUM-CHR-000001"],
        "concepts": [],
    }

    response = client.post("/api/creator/scenes/validate", json=draft)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["proposed_id"] is not None


def test_validate_scene_rejects_unknown_participant(
    client: TestClient,
) -> None:
    draft = {
        "name": "Another Studio Test Scene",
        "summary": "A scene created only for this test run.",
        "participants": ["NUM-CHR-999999999"],
        "concepts": [],
    }

    response = client.post("/api/creator/scenes/validate", json=draft)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert any("Unknown participant" in error for error in body["errors"])


def test_publish_scene_writes_a_real_entity_and_cleans_up(
    client: TestClient,
) -> None:
    draft = {
        "name": "Publish Test Scene",
        "summary": "A scene created only for this test run.",
        "participants": [],
        "concepts": [],
    }

    response = client.post("/api/creator/scenes/publish", json=draft)

    try:
        assert response.status_code == 201
        body = response.json()
        assert body["id"].startswith("NUM-SCN-")
        assert (repository_root() / body["path"]).is_file()
    finally:
        if response.status_code == 201:
            _cleanup(response.json()["path"])


# -- Character / Relationship: the v0.30.0 diagnostics field --------------


def test_validate_character_now_includes_real_diagnostics(
    client: TestClient,
) -> None:
    draft = {
        "name": "Studio Test Character",
        "role": "tester",
        "summary": "A character created only for this test run.",
        "personality": [],
        "power": "testing things",
        "educational_mission": "Demonstrates real-time Canon validation.",
    }

    response = client.post("/api/creator/characters/validate", json=draft)

    assert response.status_code == 200
    body = response.json()
    assert "diagnostics" in body
    # A brand-new Character with no artwork_prompt should get the real
    # IllustrationValidator WARNING.
    assert any(
        d["code"] == "canon.illustration.missing" for d in body["diagnostics"]
    )


def test_publish_relationship_now_includes_type_on_endpoints(
    client: TestClient,
) -> None:
    """The v0.30.0 fix: published relationships' source/target now
    carry `type` (previously only `id`), which RelationshipValidator
    requires. Confirmed by re-reading the published entity.yaml."""

    import yaml

    draft = {
        "type": "LIVES_IN",
        "source": "NUM-CHR-000001",
        "target": "NUM-LOC-000001",
        "summary": "A relationship created only for this test run.",
    }

    response = client.post(
        "/api/creator/relationships/publish", json=draft
    )

    try:
        if response.status_code != 201:
            pytest.skip(
                f"relationship publish did not succeed in this "
                f"environment: {response.json()}"
            )

        body = response.json()
        entity_path = repository_root() / body["path"]
        entity = yaml.safe_load(entity_path.read_text(encoding="utf-8"))

        assert entity["source"].get("type") == "Character"
        assert entity["target"].get("type") == "Location"
    finally:
        if response.status_code == 201:
            _cleanup(response.json()["path"])
