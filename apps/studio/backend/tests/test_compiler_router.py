"""Integration tests for `/api/compiler/*` (v0.29.0 -- "Studio
Integration", Phase 1: Compiler Integration).

Runs against this monorepo's own real Foundation
(`app.core.repository_root()` always resolves to it -- see
`compiler_service.py`'s module docstring: Studio isn't a multi-project
picker yet, "open a project" means "the repository Studio is checked
out inside of"). Each test gets a fresh `CompilerService` instance
(monkeypatched into the router module) rather than sharing the
process-wide `compiler_service` singleton, so "has a compile run yet"
tests don't depend on execution order.

Needs `httpx` (FastAPI's `TestClient` is httpx-backed as of Starlette
0.38) -- see the note added to `requirements.txt` alongside this file.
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
    """A brand-new `CompilerService` for every test -- no `_last_result`
    or cached Canon tree leaking in from a previous test or from
    whatever a previous process already compiled."""

    service = CompilerService()
    monkeypatch.setattr("app.routers.compiler.compiler_service", service)
    return service


@pytest.fixture(autouse=True)
def _clean_build_directory(synthetic_repo):
    """Compiling for real writes `build/` under the real repo root.
    Remove it before and after every test so these tests don't leave
    build artifacts behind in the working tree, and don't inherit
    stale ones from a previous run."""

    build_dir = repository_root() / "build"
    shutil.rmtree(build_dir, ignore_errors=True)
    yield
    shutil.rmtree(build_dir, ignore_errors=True)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_get_project_returns_the_real_foundation_manifest(
    client: TestClient,
) -> None:
    response = client.get("/api/compiler/project")

    assert response.status_code == 200

    body = response.json()
    assert body["foundation_id"]
    assert body["foundation_name"]
    assert body["knowledge_root"] == "knowledge"
    assert body["workspace_count"] >= 0


def test_get_canon_tree_returns_real_entities(client: TestClient) -> None:
    response = client.get("/api/compiler/canon-tree")

    assert response.status_code == 200

    body = response.json()
    assert len(body["entities"]) > 0
    assert body["summary"]["entities"] == len(body["entities"])
    assert sum(body["summary"]["entity_types"].values()) == len(body["entities"])

    first = body["entities"][0]
    assert set(first) == {"id", "type", "name", "path", "data"}
    assert first["path"].startswith("knowledge/")


def test_canon_tree_refresh_bypasses_the_cache_without_changing_content(
    client: TestClient,
) -> None:
    first = client.get("/api/compiler/canon-tree").json()
    refreshed = client.get(
        "/api/compiler/canon-tree", params={"refresh": True}
    ).json()

    assert first["summary"] == refreshed["summary"]
    assert len(first["entities"]) == len(refreshed["entities"])


def test_report_and_diagnostics_before_any_compile_say_so(
    client: TestClient,
) -> None:
    report = client.get("/api/compiler/report").json()
    assert report == {"has_compiled": False}

    diagnostics = client.get("/api/compiler/diagnostics").json()
    assert diagnostics == {"has_compiled": False, "diagnostics": []}


def test_compile_against_the_real_foundation_succeeds(
    client: TestClient,
) -> None:
    response = client.post("/api/compiler/compile")

    assert response.status_code == 200

    body = response.json()
    assert body["schema"] == "numeria.compile-report.v1"
    assert body["success"] is True
    assert body["stages_executed"] > 0
    assert isinstance(body["diagnostics"], list)
    # No extension is installed in this test environment.
    assert body["loaded_extensions"] == []


def test_report_and_diagnostics_reflect_the_last_compile(
    client: TestClient,
) -> None:
    compiled = client.post("/api/compiler/compile").json()

    report = client.get("/api/compiler/report").json()
    assert report["has_compiled"] is True
    assert report["stages_executed"] == compiled["stages_executed"]
    assert report["success"] == compiled["success"]

    diagnostics = client.get("/api/compiler/diagnostics").json()
    assert diagnostics["has_compiled"] is True
    assert len(diagnostics["diagnostics"]) == len(compiled["diagnostics"])


def test_incremental_compile_flag_is_accepted_and_still_succeeds(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/compiler/compile", params={"incremental": True}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    # First incremental run ever (no prior baseline) behaves like a
    # full compile -- see INCREMENTAL_COMPILATION.md.
    assert body["incremental"] is False


def test_get_extensions_reports_none_installed_in_this_environment(
    client: TestClient,
) -> None:
    response = client.get("/api/compiler/extensions")

    assert response.status_code == 200

    body = response.json()
    assert body["installed"] == []
    assert body["loaded"] == []
    assert body["discovery_enabled"] is True


def test_get_extensions_loaded_reflects_the_last_compiles_context(
    _fresh_compiler_service: CompilerService,
) -> None:
    """No extension is actually installed in this test environment
    (real entry-point discovery is covered end to end by
    numeria-forge's own v0.28.0 suite --
    packages/numeria-forge/tests/compiler/test_extension_wiring.py),
    so this exercises `CompilerService.get_extensions()`'s plumbing
    directly against a stand-in compile result rather than asserting
    on an empty list twice."""

    class _FakeContext:
        loaded_extensions = ("fake-extension",)

    class _FakeResult:
        context = _FakeContext()

    _fresh_compiler_service._last_result = _FakeResult()

    extensions = _fresh_compiler_service.get_extensions()

    assert extensions.loaded == ["fake-extension"]


# -- Dependency graph (v0.30.0 -- "Canon Authoring") -----------------------


def test_get_entity_dependencies_returns_the_induced_subgraph(
    client: TestClient,
) -> None:
    response = client.get(
        "/api/compiler/entity/NUM-CON-000003/dependencies"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["entity_id"] == "NUM-CON-000003"
    node_ids = {node["id"] for node in body["nodes"]}
    assert "NUM-CON-000003" in node_ids
    assert len(body["nodes"]) > 1
    assert len(body["edges"]) > 0

    for edge in body["edges"]:
        assert edge["source"] in node_ids
        assert edge["target"] in node_ids


def test_get_entity_dependencies_404s_for_an_unknown_entity(
    client: TestClient,
) -> None:
    response = client.get(
        "/api/compiler/entity/NUM-CON-999999999/dependencies"
    )

    assert response.status_code == 404


def test_get_entity_dependencies_rejects_a_bad_direction(
    client: TestClient,
) -> None:
    response = client.get(
        "/api/compiler/entity/NUM-CON-000003/dependencies",
        params={"direction": "sideways"},
    )

    assert response.status_code == 400


def test_get_entity_dependencies_direction_ancestors_only(
    client: TestClient,
) -> None:
    both = client.get(
        "/api/compiler/entity/NUM-CON-000003/dependencies",
        params={"direction": "both"},
    ).json()
    ancestors_only = client.get(
        "/api/compiler/entity/NUM-CON-000003/dependencies",
        params={"direction": "ancestors"},
    ).json()

    assert len(ancestors_only["nodes"]) <= len(both["nodes"])

