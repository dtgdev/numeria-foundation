"""Canon-Safe Story Workspace (plan rev 4, Phases 1 and 1b).

Synthetic-only tests: every Canon tree here is built under pytest's
`tmp_path` from `FIX-` ids. Nothing reads, writes, or points at a real
`knowledge/` directory -- `guard_fixture_root()` refuses any root that is
not under the system temp directory or that sits inside `knowledge/`
(plan §4a.3), and the graph cache is cleared (never reloaded) on teardown
so no test ever falls through to the repository's own Canon.

Run (from apps/studio/backend): `python -m pytest tests/test_canon_integrity.py`
Do NOT run the other suites in this directory as part of this feature's
verification (plan §4a.2).
"""

from __future__ import annotations

import errno
import hashlib
from pathlib import Path

import pytest
import yaml

from app.core import (
    CANON_ROOT_ENV,
    CanonRootRejected,
    guard_fixture_root,
    load_canon,
)
from app.services import AmbiguousEntityIdError, GraphService, graph_service


# ------------------------------------------------------------ helpers


def _write(root: Path, folder: str, name: str, data: object) -> Path:
    path = root / "knowledge" / folder / name / "entity.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else yaml.safe_dump(data)
    path.write_text(text, encoding="utf-8")
    return path


def _book(book_id: str, title: str) -> dict[str, object]:
    return {"id": book_id, "type": "Book", "title": title, "status": "CANON"}


def _rel(
    rel_id: str, rel_type: str, source: str, target: str
) -> dict[str, object]:
    return {
        "id": rel_id,
        "type": rel_type,
        "source": {"id": source},
        "target": {"id": target},
    }


def _tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file():
            digest.update(str(path.relative_to(root)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


@pytest.fixture()
def fixture_root(tmp_path: Path) -> Path:
    root = tmp_path / "canon"
    (root / "knowledge").mkdir(parents=True)
    # Synthetic-only guard: refuse to continue if this is not a temp root.
    return guard_fixture_root(root)


@pytest.fixture()
def canon(fixture_root: Path) -> Path:
    """F4 + F7 + mismatch + duplicate edges + multiple Productions."""
    r = fixture_root
    _write(r, "books", "FIX-BOOK-000901-unrelated-tale", _book("FIX-BOOK-000901", "Unrelated Tale"))
    # F4: one entity id declared by two files.
    _write(r, "books", "FIX-BOOK-000904-star-path-a", _book("FIX-BOOK-000904", "Star Path"))
    _write(r, "books", "FIX-BOOK-000904-star-path-b", _book("FIX-BOOK-000904", "Star Path"))
    # F4: one relationship id declared by two files.
    _write(r, "relationships", "FIX-REL-000001-a", _rel("FIX-REL-000001", "PART_OF_BOOK", "FIX-SCN-000001", "FIX-BOOK-000901"))
    _write(r, "relationships", "FIX-REL-000001-b", _rel("FIX-REL-000001", "PART_OF_BOOK", "FIX-SCN-000002", "FIX-BOOK-000901"))
    _write(r, "scenes", "FIX-SCN-000001-one", {"id": "FIX-SCN-000001", "type": "Scene", "name": "One"})
    _write(r, "scenes", "FIX-SCN-000002-two", {"id": "FIX-SCN-000002", "type": "Scene", "name": "Two"})
    # ID/path mismatch.
    _write(r, "scenes", "FIX-SCN-000009-misfiled", {"id": "FIX-SCN-000003", "type": "Scene", "name": "Three"})
    # F7: relationship missing source.id; entity missing id.
    _write(r, "relationships", "FIX-REL-000002-no-source", {"id": "FIX-REL-000002", "type": "PART_OF_BOOK", "source": {}, "target": {"id": "FIX-BOOK-000901"}})
    _write(r, "scenes", "FIX-SCN-000004-no-id", {"type": "Scene", "name": "No id"})
    # F7: PART_OF_BOOK pointing at a missing Book (kept as a relationship;
    # resolving it to Broken is the frontend selector's job).
    _write(r, "relationships", "FIX-REL-000003-missing-target", _rel("FIX-REL-000003", "PART_OF_BOOK", "FIX-SCN-000002", "FIX-BOOK-000999"))
    # Malformed YAML.
    _write(r, "scenes", "FIX-SCN-000005-malformed", "id: [unclosed\n")
    # Duplicate edge (same type/source/target, distinct ids).
    _write(r, "relationships", "FIX-REL-000004-edge-a", _rel("FIX-REL-000004", "FEATURES_CHARACTER", "FIX-SCN-000001", "FIX-CHR-000001"))
    _write(r, "relationships", "FIX-REL-000005-edge-b", _rel("FIX-REL-000005", "FEATURES_CHARACTER", "FIX-SCN-000001", "FIX-CHR-000001"))
    # More than one Production for one Book.
    _write(r, "productions", "FIX-PROD-000001-a", {"id": "FIX-PROD-000001", "type": "Production", "name": "A", "book": {"id": "FIX-BOOK-000901"}})
    _write(r, "productions", "FIX-PROD-000002-b", {"id": "FIX-PROD-000002", "type": "Production", "name": "B", "book": {"id": "FIX-BOOK-000901"}})
    return r


@pytest.fixture()
def client(canon: Path, monkeypatch: pytest.MonkeyPatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv(CANON_ROOT_ENV, str(canon))
    GraphService.graph.cache_clear()
    try:
        yield TestClient(app)
    finally:
        # Clear only -- never reload, so nothing falls through to the
        # repository's real Canon after the env var is removed.
        GraphService.graph.cache_clear()


# ------------------------------------------------------- guard (§4a.3)


def test_guard_refuses_knowledge_and_non_temp_roots(tmp_path: Path) -> None:
    inside = tmp_path / "x" / "knowledge" / "y"
    (inside / "knowledge").mkdir(parents=True)
    with pytest.raises(CanonRootRejected):
        guard_fixture_root(inside)

    with pytest.raises(CanonRootRejected):
        guard_fixture_root(Path("/"))

    with pytest.raises(CanonRootRejected):
        guard_fixture_root(tmp_path / "no-knowledge-dir")


def test_env_root_is_guarded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(CANON_ROOT_ENV, "/")
    GraphService.graph.cache_clear()
    try:
        with pytest.raises(CanonRootRejected):
            graph_service.graph()
    finally:
        GraphService.graph.cache_clear()


# --------------------------------------------------- loader (Phase 1)


def test_load_issues_are_reported_not_skipped(canon: Path) -> None:
    graph = load_canon(canon)
    issues = {(i.category, Path(i.path).parent.name) for i in graph.integrity.load_issues}
    assert ("missing_endpoint", "FIX-REL-000002-no-source") in issues
    assert ("missing_id", "FIX-SCN-000004-no-id") in issues
    assert ("malformed", "FIX-SCN-000005-malformed") in issues
    # The rest of the graph still loads.
    assert any(e.id == "FIX-BOOK-000901" for e in graph.entities)


def test_unreadable_file_does_not_fail_the_load(
    canon: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F6: one unreadable file -> `unreadable` issue, never a crash."""
    target = canon / "knowledge" / "scenes" / "FIX-SCN-000002-two" / "entity.yaml"
    original = Path.read_text

    def fake_read_text(self: Path, *args: object, **kwargs: object) -> str:
        if self == target:
            raise OSError(errno.EDEADLK, "Resource deadlock avoided")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fake_read_text)
    graph = load_canon(canon)

    unreadable = [i for i in graph.integrity.load_issues if i.category == "unreadable"]
    assert [Path(i.path).parent.name for i in unreadable] == ["FIX-SCN-000002-two"]
    assert not any(e.id == "FIX-SCN-000002" for e in graph.entities)
    assert any(e.id == "FIX-SCN-000001" for e in graph.entities)


def test_duplicate_ids_and_other_integrity_indexes(canon: Path) -> None:
    integrity = load_canon(canon).integrity
    duplicates = {d.id: d.paths for d in integrity.duplicate_ids}

    assert set(duplicates) == {"FIX-BOOK-000904", "FIX-REL-000001"}
    assert len(duplicates["FIX-BOOK-000904"]) == 2
    assert len(duplicates["FIX-REL-000001"]) == 2

    assert [(m.id, m.directory_id) for m in integrity.id_path_mismatches] == [
        ("FIX-SCN-000003", "FIX-SCN-000009")
    ]
    assert [d.relationship_ids for d in integrity.duplicate_relationships] == [
        ["FIX-REL-000004", "FIX-REL-000005"]
    ]
    assert [
        (m.book_id, m.production_ids) for m in integrity.multiple_productions
    ] == [("FIX-BOOK-000901", ["FIX-PROD-000001", "FIX-PROD-000002"])]


def test_loader_is_read_only(canon: Path) -> None:
    before = _tree_digest(canon)
    load_canon(canon)
    assert _tree_digest(canon) == before


# ------------------------------------------- ambiguous ids (Phase 1b)


def test_get_entity_never_picks_a_duplicate(
    canon: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(CANON_ROOT_ENV, str(canon))
    GraphService.graph.cache_clear()
    try:
        with pytest.raises(AmbiguousEntityIdError) as raised:
            graph_service.get_entity("FIX-BOOK-000904")
        assert len(raised.value.paths) == 2
        assert graph_service.get_entity("FIX-BOOK-000901") is not None
        assert graph_service.get_entity("FIX-BOOK-000999") is None
    finally:
        GraphService.graph.cache_clear()


def test_entity_routes_409_200_404(client, canon: Path) -> None:
    before = _tree_digest(canon)

    for route in (
        "/api/graph/entity/FIX-BOOK-000904",
        "/api/graph/entity/FIX-BOOK-000904/neighbors",
    ):
        response = client.get(route)
        assert response.status_code == 409
        detail = response.json()["detail"]
        assert detail["code"] == "ambiguous_id"
        assert detail["id"] == "FIX-BOOK-000904"
        assert len(detail["paths"]) == 2
        assert all("FIX-BOOK-000904" in path for path in detail["paths"])

    unique = client.get("/api/graph/entity/FIX-BOOK-000901")
    assert unique.status_code == 200
    assert set(unique.json()) == {"id", "type", "name", "path", "data"}
    assert unique.json()["id"] == "FIX-BOOK-000901"

    assert client.get("/api/graph/entity/FIX-BOOK-000999").status_code == 404

    integrity = client.get("/api/graph/integrity")
    assert integrity.status_code == 200
    assert {d["id"] for d in integrity.json()["duplicate_ids"]} == {
        "FIX-BOOK-000904",
        "FIX-REL-000001",
    }

    # List endpoints never collapse duplicates.
    books = client.get("/api/graph/entities", params={"type": "Book"}).json()
    assert [b["id"] for b in books].count("FIX-BOOK-000904") == 2

    assert _tree_digest(canon) == before
