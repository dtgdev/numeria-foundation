"""Route coverage (Canon Write Access Hardening §5.1, C1, A1-A3).

Fails the build when a mutating route isn't registered, a Canon-writing
route lacks the Canon write guard or its registered capability, a route
can reach a Canon write without being registered, or a route answers a
cross-site write. Synthetic data only (C2): one synthetic foundation per
module under the OS temp folder; every refused case checks the Canon test
root and ledger are byte-identical.
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

import synthetic_foundation as fx
from app.core.canon_guard import ACTION_TEXT, MEMBERSHIP_DELEGATED, guard_capability
from app.core.cross_site import StudioRequestGuard
from app.core.route_registry import CANON_WRITING, NON_CANON, PLANNED
from app.main import app
from canon_callgraph import CallGraph

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
REPO_ROOT = Path(__file__).resolve().parents[4]

#: Routes the name-based call graph links to a Canon write that verifiably
#: can't write Canon (Phase 0 inventory, re-verified at 3ac8ba1).
KNOWN_FALSE_POSITIVES: dict[tuple[str, str], str] = {
    ("POST", "/api/compiler/compile"): (
        "name collision: Compiler.compile -> execute_timed -> <stage>.execute matches "
        "PublishCharactersStage.execute -> ConceptCreatorService.publish; the compile "
        "pipeline only writes build output under build/ (Appendix B)"
    ),
}

#: The membership routes need valid bodies to reach forge's own check.
MEMBERSHIP_BODIES = {
    ("POST", "/api/workspaces/{workspace_id}/members"): {"user": fx.FIX_OUTSIDER, "role": "viewer"},
    ("PATCH", "/api/workspaces/{workspace_id}/members/{membership_id}"): {"role": "editor"},
    ("DELETE", "/api/workspaces/{workspace_id}/members/{membership_id}"): None,
    ("POST", "/api/workspaces/{workspace_id}/transfer-ownership"): {"to_user": fx.FIX_EDITOR},
}


def _mutating_routes() -> dict[tuple[str, str], APIRoute]:
    found: dict[tuple[str, str], APIRoute] = {}
    for route in app.routes:
        if isinstance(route, APIRoute):
            for method in route.methods & MUTATING:
                found[(method, route.path)] = route
    return found


def _guard_capabilities(route: APIRoute) -> list[str]:
    capabilities: list[str] = []

    def walk(dependant) -> None:
        for sub in dependant.dependencies:
            capability = guard_capability(sub.call)
            if capability:
                capabilities.append(capability)
            walk(sub)

    walk(route.dependant)
    return capabilities


def _fill(path: str) -> str:
    def value(match: re.Match) -> str:
        name = match.group(1)
        return {
            "workspace_id": fx.FIX_WORKSPACE,
            "membership_id": "NUM-MEM-000003",
            "draft_id": "00000000-0000-4000-8000-000000000001",
        }.get(name, "FIX-PARAM-000001")

    return re.sub(r"\{([^}]+)\}", value, path)


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for folder in (root / "knowledge", root / "canon-integrity")
        if folder.exists()
        for path in folder.rglob("*")
        if path.is_file() and path.name != ".write.lock"
    }


def _send(client: TestClient, method: str, path: str, body=None, **kwargs):
    if body is None and method in {"POST", "PUT", "PATCH"}:
        body = {}
    if body is None:
        return client.request(method, path, **kwargs)
    return client.request(method, path, json=body, **kwargs)


# --------------------------------------------------------------- fixtures


@pytest.fixture(scope="module")
def repo(tmp_path_factory) -> Path:
    from app.core import CANON_ROOT_ENV
    from app.services import GraphService
    from app.services.compiler_service import CompilerService

    root = fx.build(tmp_path_factory.mktemp("registry") / "fix-repo", with_git=True)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(CANON_ROOT_ENV, str(root))
        GraphService.graph.cache_clear()
        CompilerService._clear_knowledge_model_cache()
        yield root
    GraphService.graph.cache_clear()
    CompilerService._clear_knowledge_model_cache()


def _signed_in(user_id: str) -> TestClient:
    from app.services.session import SESSION_COOKIE_NAME

    client = TestClient(app)
    response = client.post("/api/auth/login", json={"identifier": user_id})
    assert response.status_code == 200, response.text
    client.cookies.set(SESSION_COOKIE_NAME, fx.session_token(response))
    return client


@pytest.fixture(scope="module")
def clients(repo: Path) -> dict[str, TestClient]:
    return {
        "anonymous": TestClient(app),
        "owner": _signed_in(fx.FIX_OWNER),
        "viewer": _signed_in(fx.FIX_VIEWER),
        "outsider": _signed_in(fx.FIX_OUTSIDER),
    }


# ----------------------------------------------------- 1-2: registry and runtime


def test_every_mutating_route_is_registered_and_every_entry_exists() -> None:
    app_routes = set(_mutating_routes())
    canon = {(r.method, r.path) for r in CANON_WRITING}
    other = {(r.method, r.path) for r in NON_CANON}
    planned = {(r.method, r.path) for r in PLANNED}

    assert len(canon) == 73 and len(other) == 27
    assert not canon & other
    assert app_routes - (canon | other) == set(), "unregistered mutating route(s)"
    assert (canon | other) - app_routes == set(), "registry lists route(s) that no longer exist"
    # Appendix C (left to Goal B): once built, they must move into the registry proper.
    assert not planned & app_routes, "a planned route now exists; register it with its guard"


def test_registered_capabilities_are_known() -> None:
    assert {r.capability for r in CANON_WRITING} <= set(ACTION_TEXT)
    known = {"public", "signed-in", "workspace.read", "compile.run", "media.generate", "media.approve"}
    assert {r.capability for r in NON_CANON} <= known
    assert {r.path for r in NON_CANON if r.capability == "public"} == {
        "/api/auth/login",
        "/api/auth/logout",
        # B1: the passkey ceremonies themselves can't need a session. The
        # registration ones still need a CLI set-up code or a recent
        # passkey session (tests/test_passkeys.py).
        "/api/auth/passkey/options",
        "/api/auth/passkey/verify",
        "/api/auth/passkey/register/options",
        "/api/auth/passkey/register/verify",
    }
    assert {r.path for r in NON_CANON if r.capability == "signed-in"} == {
        "/api/auth/sessions/{session_id}",
        "/api/auth/passkeys/{credential_id}",
    }
    assert {r.capability for r in PLANNED} == {"media.approve"}


@pytest.mark.parametrize("entry", CANON_WRITING, ids=lambda r: f"{r.number}-{r.method}-{r.path}")
def test_canon_route_carries_the_guard_with_its_registered_capability(entry) -> None:
    route = _mutating_routes()[(entry.method, entry.path)]
    assert _guard_capabilities(route) == [entry.capability]


def test_no_other_route_carries_a_canon_write_guard() -> None:
    canon = {(r.method, r.path) for r in CANON_WRITING}
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods:
            if (method, route.path) not in canon:
                assert _guard_capabilities(route) == [], (method, route.path)


def test_the_cross_site_check_wraps_every_route() -> None:
    """A3 is one middleware for the whole app, inside CORS; the
    behavioural test below sends every mutating route a cross-site write."""

    classes = [m.cls for m in app.user_middleware]
    assert StudioRequestGuard in classes
    from fastapi.middleware.cors import CORSMiddleware

    # user_middleware is outermost-first: CORS wraps the guard.
    assert classes.index(CORSMiddleware) < classes.index(StudioRequestGuard)


ALL_MUTATING = sorted(
    [(r.method, r.path) for r in CANON_WRITING] + [(r.method, r.path) for r in NON_CANON]
)


@pytest.mark.parametrize("method,path", ALL_MUTATING, ids=[f"{m}-{p}" for m, p in ALL_MUTATING])
def test_every_mutating_route_refuses_a_cross_site_write(repo: Path, clients, method: str, path: str) -> None:
    owner = clients["owner"]
    before = _snapshot(repo)
    url = _fill(path)
    cases = [
        {"X-Numeria-Request": ""},
        {"Origin": "https://evil.example"},
    ]
    for headers in cases:
        response = _send(owner, method, url, headers=headers)
        assert response.status_code == 403, (headers, response.text)
        assert response.json()["detail"]["code"] == "cross_site_refused"
    assert _snapshot(repo) == before


# --------------------------------------------------------------- 3: static test


def test_no_route_can_reach_a_canon_write_unless_registered() -> None:
    graph = CallGraph(REPO_ROOT)
    registered = {(r.method, r.path) for r in CANON_WRITING}
    unexpected = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        endpoint = route.endpoint
        rel = Path(inspect.getsourcefile(endpoint)).resolve().relative_to(REPO_ROOT).as_posix()
        qualname = f"{rel}:{endpoint.__qualname__}"
        if qualname not in graph.reach:
            continue
        for method in route.methods:
            key = (method, route.path)
            if key in registered or key in KNOWN_FALSE_POSITIVES:
                continue
            unexpected.append((method, route.path, " -> ".join(graph.chain(qualname))))
    assert unexpected == [], "route(s) can reach a Canon write without being registered"


def test_known_false_positives_are_not_registered_as_canon_writing() -> None:
    registered = {(r.method, r.path) for r in CANON_WRITING}
    assert not set(KNOWN_FALSE_POSITIVES) & registered
    assert set(KNOWN_FALSE_POSITIVES) <= {(r.method, r.path) for r in NON_CANON}


# --------------------------------------------------------- 4: fail closed (A2)


def test_a_route_without_the_guard_fails_closed(repo: Path) -> None:
    from numeria_forge.integrity import open_canon_write

    from app.core.canon_writes import canon_knowledge_root

    def unguarded_write() -> dict:
        with open_canon_write(canon_knowledge_root()) as write:
            write.create_file(canon_knowledge_root() / "characters" / "fix-unguarded" / "entity.yaml", "id: X\n")
        return {"written": True}

    path = "/api/__test__/unguarded-canon-write"
    app.router.add_api_route(path, unguarded_write, methods=["POST"])
    try:
        before = _snapshot(repo)
        response = _signed_in(fx.FIX_OWNER).post(path)
        assert response.status_code == 500, response.text
        assert response.json()["detail"]["code"] == "canon_write_unguarded"
        assert _snapshot(repo) == before
    finally:
        app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", None) != path]
    assert path not in {getattr(r, "path", None) for r in app.routes}


# ----------------------------------------------------------- 5: per-route


@pytest.mark.parametrize("entry", CANON_WRITING, ids=lambda r: f"{r.number}-{r.method}-{r.path}")
def test_per_route_refusals_and_guard_admission(repo: Path, clients, entry, monkeypatch) -> None:
    """Signed out -> 401; a member without the capability -> 403; an owner
    of another workspace only -> 403; the owner -> admitted by the guard.
    Every refusal leaves the Canon test root and ledger byte-identical.
    That each route then *succeeds* with valid input is tested route by
    route in ``test_route_success.py``."""

    import app.core.canon_guard as guard_module

    url = _fill(entry.path)
    body = MEMBERSHIP_BODIES.get((entry.method, entry.path))
    before = _snapshot(repo)

    response = _send(clients["anonymous"], entry.method, url, body)
    assert response.status_code == 401, response.text
    assert response.json()["detail"]["code"] == "sign_in_required"

    for who in ("viewer", "outsider"):
        response = _send(clients[who], entry.method, url, body)
        code = response.json()["detail"]["code"]
        if entry.capability == MEMBERSHIP_DELEGATED:
            # forge checks the target workspace (members.manage /
            # workspace.owner.change). For transfer-ownership its refusal of a
            # non-owner is the existing 409 `not-an-owner`.
            assert (response.status_code, code.startswith("permissions.denied.")) == (403, True) or (
                response.status_code, code
            ) == (409, "membership.error.not-an-owner"), (who, response.text)
        else:
            assert response.status_code == 403, (who, response.text)
            assert code == "permission_denied", (who, code)

    assert _snapshot(repo) == before

    admitted: list[str] = []
    real_resolve = guard_module._resolve

    def spy(request, capability):
        user = real_resolve(request, capability)
        admitted.append(capability)
        return user

    monkeypatch.setattr(guard_module, "_resolve", spy)
    response = _send(clients["owner"], entry.method, url, body)
    assert admitted == [entry.capability], response.text
    assert response.status_code not in (401, 403), response.text
    detail = response.json().get("detail") if response.headers.get("content-type", "").startswith("application/json") else None
    if isinstance(detail, dict):
        assert detail.get("code") not in {"cross_site_refused", "canon_access_not_configured", "canon_write_unguarded"}
