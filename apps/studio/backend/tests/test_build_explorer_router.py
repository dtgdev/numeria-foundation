"""Integration tests for `/api/build/*` (v0.32.0 -- "Studio
Integration", Phase 4: Visual Build Explorer).

Runs against this monorepo's own real Foundation, same as
`test_compiler_router.py`/`test_creator_router.py`. Books/Lessons/
Graph read the real, always-loadable `CanonicalKnowledgeModel`
(no compile has to run first, matching `get_canon_tree()`'s existing
behavior); generated-asset content (readme/lesson/teacher-guide/
metadata) is `None` in these tests since `build/` is deliberately
wiped before every test (see `_clean_build_directory`) -- that's
itself the thing being tested, not a gap: "not generated yet" must
never be a 500. History and Canon-diff are exercised with real
`build/studio/history.jsonl` writes and real `git log`/`git diff`
against this repository's own commits.
"""

from __future__ import annotations

import shutil

import pytest
from fastapi.testclient import TestClient

from app.core import repository_root
from app.main import app
from app.services.compiler_service import CompilerService



@pytest.fixture(autouse=True)
def _use_synthetic_repo(synthetic_repo):
    """canon-write-integrity §8: run against a synthetic temp foundation,
    never the real checkout's Canon or build output."""

    return synthetic_repo

@pytest.fixture(autouse=True)
def _fresh_compiler_service(monkeypatch: pytest.MonkeyPatch) -> CompilerService:
    service = CompilerService()
    monkeypatch.setattr("app.routers.build_explorer.compiler_service", service)
    monkeypatch.setattr("app.routers.compiler.compiler_service", service)
    return service


@pytest.fixture(autouse=True)
def _clean_build_directory(synthetic_repo):
    """Same isolation `test_compiler_router.py` already relies on --
    `build/studio/history.jsonl` lives under `build/`, so wiping it
    between tests also keeps compile-history tests independent of
    execution order and of whatever a previous local `forge compile`
    run may have left behind."""

    build_dir = repository_root() / "build"
    shutil.rmtree(build_dir, ignore_errors=True)
    yield
    shutil.rmtree(build_dir, ignore_errors=True)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# -- Books ------------------------------------------------------------


def test_list_books_returns_the_real_canon_book(client: TestClient) -> None:
    response = client.get("/api/build/books")

    assert response.status_code == 200
    books = response.json()
    assert len(books) >= 1
    assert any(book["id"] == "NUM-BOOK-000001" for book in books)


def test_get_book_returns_scenes_and_none_content_before_any_compile(
    client: TestClient,
) -> None:
    response = client.get("/api/build/books/NUM-BOOK-000001")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "NUM-BOOK-000001"
    assert len(body["scenes"]) >= 1
    # build/ was just wiped by the autouse fixture -- nothing has been
    # generated yet, so every asset's content must be None, never a
    # crash.
    assert body["readme"]["content"] is None


def test_get_book_404s_for_an_unknown_book(client: TestClient) -> None:
    response = client.get("/api/build/books/NUM-BOOK-999999")

    assert response.status_code == 404


# -- Lessons ------------------------------------------------------------


def test_list_lessons_returns_real_canon_lessons(client: TestClient) -> None:
    response = client.get("/api/build/lessons")

    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_get_lesson_returns_the_real_canon_lesson(client: TestClient) -> None:
    response = client.get("/api/build/lessons/NUM-LESSON-000001")

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "FIX Lesson"
    assert body["grade_band"] == "Early"
    # build/ was just wiped -- no compile has generated lesson.md yet.
    assert body["lesson"]["content"] is None


def test_get_lesson_404s_for_an_unknown_lesson(client: TestClient) -> None:
    response = client.get("/api/build/lessons/NUM-LES-999999")

    assert response.status_code == 404


# -- Full graph -----------------------------------------------------


def test_get_full_graph_returns_every_canon_entity(client: TestClient) -> None:
    canon_tree = client.get("/api/compiler/canon-tree").json()
    response = client.get("/api/build/graph")

    assert response.status_code == 200
    body = response.json()
    assert len(body["nodes"]) == canon_tree["summary"]["entities"]
    assert isinstance(body["edges"], list)


# -- History ------------------------------------------------------------


def test_history_is_empty_before_any_compile(client: TestClient) -> None:
    response = client.get("/api/build/history")

    assert response.status_code == 200
    assert response.json() == []


def test_history_records_after_a_real_compile(client: TestClient) -> None:
    compile_response = client.post("/api/compiler/compile")
    assert compile_response.status_code == 200

    history_response = client.get("/api/build/history")
    assert history_response.status_code == 200

    entries = history_response.json()
    assert len(entries) == 1
    assert entries[0]["success"] == compile_response.json()["success"]
    assert entries[0]["git_commit"] is not None


def test_compare_history_404s_for_unknown_ids(client: TestClient) -> None:
    response = client.get(
        "/api/build/history/compare",
        params={"from_id": "nope", "to_id": "also-nope"},
    )

    assert response.status_code == 404


def test_compare_two_real_compiles(client: TestClient) -> None:
    client.post("/api/compiler/compile")
    client.post("/api/compiler/compile", params={"incremental": "true"})

    entries = client.get("/api/build/history").json()
    assert len(entries) == 2

    response = client.get(
        "/api/build/history/compare",
        params={"from_id": entries[1]["id"], "to_id": entries[0]["id"]},
    )

    assert response.status_code == 200
    comparison = response.json()
    assert comparison["before"]["id"] == entries[1]["id"]
    assert comparison["after"]["id"] == entries[0]["id"]
    # The second compile ran with incremental=true, the first didn't --
    # a real, guaranteed delta between the two.
    assert any(
        delta["field"] == "incremental" for delta in comparison["deltas"]
    )


# -- Canon revisions / diff -------------------------------------------


def test_list_canon_revisions_returns_real_git_history(
    client: TestClient,
) -> None:
    response = client.get("/api/build/canon-revisions")

    assert response.status_code == 200
    revisions = response.json()
    assert len(revisions) > 0
    assert len(revisions[0]["commit"]) == 40


def test_canon_diff_between_head_and_itself_is_empty(
    client: TestClient,
) -> None:
    response = client.get(
        "/api/build/canon-diff", params={"from_ref": "HEAD", "to_ref": "HEAD"}
    )

    assert response.status_code == 200
    assert response.json()["files"] == []


def test_canon_diff_rejects_an_invalid_ref(client: TestClient) -> None:
    response = client.get(
        "/api/build/canon-diff",
        params={"from_ref": "--upload-pack=/bin/sh", "to_ref": "HEAD"},
    )

    assert response.status_code == 400
