"""Cross-site protection, local-only binding and no-spend guards
(Canon Write Access Hardening A3, A8, C4; acceptance §5.1 items 6 and 8,
§5.2 item 5). Synthetic data only."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import synthetic_foundation as fx
from app.core.cross_site import (
    DEFAULT_ORIGINS,
    StudioConfigurationError,
    allowed_origins,
    check_bind_address,
)
from app.core.route_registry import CANON_WRITING
from app.main import app

BACKEND = Path(__file__).resolve().parents[1]
STUDIO_ORIGIN = "http://127.0.0.1:5173"


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for folder in (root / "knowledge", root / "canon-integrity")
        if folder.exists()
        for path in folder.rglob("*")
        if path.is_file() and path.name != ".write.lock"
    }


@pytest.fixture
def owner(synthetic_repo, signed_in) -> TestClient:
    return signed_in(TestClient(app))


def _character(name: str = "FIX Cross Site") -> dict:
    return {
        "name": name,
        "role": "FIX role",
        "summary": "FIX synthetic summary",
        "personality": [],
        "power": "FIX power",
        "educational_mission": "FIX mission",
    }


# Representative routes, one per request kind (§5.1 item 6).
JSON_ROUTE = ("POST", "/api/creator/characters/publish")
NO_BODY_ROUTE = ("POST", "/api/artwork-authoring/artwork-takes/FIX-TAKE-000001/approve")
FORM_ROUTE = ("POST", "/api/artwork-authoring/artwork/FIX-ART-000001/takes/upload")
SIMPLE_ROUTES = [
    (r.method, r.path.replace("{", "").replace("}", "").replace("_id", "-FIX-000001")) for r in CANON_WRITING if r.simple
]


def _refusal_cases() -> list[tuple[str, dict, str | None]]:
    """(label, headers to set, header to remove)."""

    return [
        ("origin-not-allowed", {"Origin": "https://evil.example"}, None),
        ("origin-null", {"Origin": "null"}, None),
        ("origin-missing", {}, "Origin"),
        ("sec-fetch-site-cross-site", {"Sec-Fetch-Site": "cross-site"}, None),
        ("custom-header-missing", {}, "X-Numeria-Request"),
        ("custom-header-wrong", {"X-Numeria-Request": "yes"}, None),
        ("host-not-loopback", {"Host": "evil.example:8001"}, None),
        ("host-wrong-port", {"Host": "127.0.0.1:9999"}, None),
        ("host-missing-port", {"Host": "127.0.0.1"}, None),
    ]


def _request(client: TestClient, method: str, path: str, *, set_headers: dict, drop: str | None, kind: str):
    if drop:
        client.headers.pop(drop, None)
    kwargs: dict = {"headers": set_headers}
    if kind == "json":
        kwargs["json"] = _character()
    elif kind == "form":
        kwargs["files"] = {"file": ("fix.wav", b"RIFF0000WAVE", "audio/wav")}
        kwargs["data"] = {"voice_line_id": "FIX-VL-000001"}
    return client.request(method, path, **kwargs)


@pytest.mark.parametrize("label,set_headers,drop", _refusal_cases(), ids=[c[0] for c in _refusal_cases()])
@pytest.mark.parametrize(
    "kind,route",
    [("json", JSON_ROUTE), ("none", NO_BODY_ROUTE), ("form", FORM_ROUTE)],
    ids=["json", "no-body", "form-upload"],
)
def test_representative_routes_refuse_each_cross_site_case(
    synthetic_repo, signed_in, kind, route, label, set_headers, drop
) -> None:
    client = signed_in(TestClient(app))
    before = _snapshot(synthetic_repo)
    response = _request(client, *route, set_headers=set_headers, drop=drop, kind=kind)
    assert response.status_code == 403, (label, response.text)
    assert response.json()["detail"]["code"] == "cross_site_refused"
    assert _snapshot(synthetic_repo) == before


@pytest.mark.parametrize("label,set_headers,drop", _refusal_cases(), ids=[c[0] for c in _refusal_cases()])
@pytest.mark.parametrize("method,path", SIMPLE_ROUTES, ids=[p for _, p in SIMPLE_ROUTES])
def test_every_simple_canon_route_refuses_each_cross_site_case(
    synthetic_repo, signed_in, method, path, label, set_headers, drop
) -> None:
    """The 22 routes a web page could send without a preflight before A3."""

    client = signed_in(TestClient(app))
    before = _snapshot(synthetic_repo)
    response = _request(client, method, path, set_headers=set_headers, drop=drop, kind="none")
    assert response.status_code == 403, (label, response.text)
    assert response.json()["detail"]["code"] == "cross_site_refused"
    assert _snapshot(synthetic_repo) == before


def test_representative_routes_are_real_routes() -> None:
    from fastapi.routing import APIRoute
    import re

    patterns = [
        (m, re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", r.path) + "$"))
        for r in app.routes if isinstance(r, APIRoute) for m in r.methods
    ]
    for method, path in (JSON_ROUTE, NO_BODY_ROUTE, FORM_ROUTE, *SIMPLE_ROUTES):
        assert any(m == method and p.match(path) for m, p in patterns), (method, path)
    assert len(SIMPLE_ROUTES) == 22


def test_the_form_route_admits_the_studio(owner: TestClient) -> None:
    """The form-upload representative passes the cross-site check when
    sent like the Studio sends it (the handler then 404s the FIX id)."""

    response = owner.post(
        FORM_ROUTE[1], files={"file": ("fix.png", b"\x89PNG", "image/png")}
    )
    assert response.status_code not in (401, 403), response.text


def test_an_allowed_studio_origin_with_the_header_is_admitted(owner: TestClient, synthetic_repo) -> None:
    response = owner.post("/api/creator/characters/publish", json=_character("FIX Allowed Origin"))
    assert response.status_code == 201, response.text
    for origin in DEFAULT_ORIGINS:
        response = owner.post(
            "/api/creator/characters/validate", json=_character(), headers={"Origin": origin}
        )
        assert response.status_code == 200, (origin, response.text)
    response = owner.post(
        "/api/creator/characters/validate",
        json=_character(),
        headers={"Origin": "http://localhost:5174", "Host": "localhost:8001", "Sec-Fetch-Site": "same-site"},
    )
    assert response.status_code == 200, response.text


def test_reads_need_a_loopback_host_but_no_origin(synthetic_repo) -> None:
    client = TestClient(app)
    client.headers.pop("Origin")
    client.headers.pop("X-Numeria-Request")
    assert client.get("/api/graph/summary").status_code == 200
    rebinding = client.get("/api/graph/summary", headers={"Host": "rebind.evil.example:8001"})
    assert rebinding.status_code == 403
    assert rebinding.json()["detail"]["code"] == "cross_site_refused"


def test_a_refusal_to_an_allowed_origin_still_carries_cors_headers(owner: TestClient) -> None:
    response = owner.post("/api/creator/characters/publish", json=_character(), headers={"X-Numeria-Request": ""})
    assert response.status_code == 403
    assert response.headers.get("access-control-allow-origin") == STUDIO_ORIGIN


def test_preflight_from_a_disallowed_origin_gets_no_allow_origin(synthetic_repo) -> None:
    client = TestClient(app)
    headers = {
        "Origin": "https://evil.example",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-numeria-request",
    }
    response = client.options("/api/creator/characters/publish", headers=headers)
    assert "access-control-allow-origin" not in response.headers

    response = client.options(
        "/api/creator/characters/publish", headers={**headers, "Origin": "null"}
    )
    assert "access-control-allow-origin" not in response.headers

    allowed = client.options("/api/creator/characters/publish", headers={**headers, "Origin": STUDIO_ORIGIN})
    assert allowed.headers.get("access-control-allow-origin") == STUDIO_ORIGIN
    allowed_headers = allowed.headers.get("access-control-allow-headers", "").lower()
    assert "*" not in allowed_headers and "x-numeria-request" in allowed_headers


# ---------------------------------------------------------- extra origins


def test_extra_origins_must_be_loopback() -> None:
    assert "http://127.0.0.1:5191" in allowed_origins({"NUMERIA_STUDIO_EXTRA_ORIGINS": "http://127.0.0.1:5191"})
    for bad in ("http://192.168.1.10:5173", "https://evil.example", "http://127.0.0.1", "null", "http://localhost:5173/x"):
        with pytest.raises(StudioConfigurationError):
            allowed_origins({"NUMERIA_STUDIO_EXTRA_ORIGINS": f"http://127.0.0.1:5191,{bad}"})


def _start_backend(env_extra: dict, args: list[str]) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    env.update({"NUMERIA_NO_DOTENV": "1", **env_extra})
    return subprocess.run(
        [sys.executable, *args], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120
    )


def test_a_non_loopback_extra_origin_stops_the_backend_starting() -> None:
    result = _start_backend(
        {"NUMERIA_STUDIO_EXTRA_ORIGINS": "http://192.168.1.10:5173"}, ["-c", "import app.main"]
    )
    assert result.returncode != 0
    assert "StudioConfigurationError" in result.stderr


# ------------------------------------------------------------ A8: loopback


def test_bind_address_rules() -> None:
    check_bind_address(["uvicorn", "app.main:app", "--host", "127.0.0.1"], {})
    check_bind_address(["uvicorn", "app.main:app", "--host=::1"], {})
    check_bind_address(["uvicorn", "app.main:app"], {})
    for host in ("0.0.0.0", "192.168.1.5", "::", "studio.example"):
        with pytest.raises(StudioConfigurationError):
            check_bind_address(["uvicorn", "app.main:app", "--host", host], {})
    with pytest.raises(StudioConfigurationError):
        check_bind_address([], {"UVICORN_HOST": "0.0.0.0"})
    with pytest.raises(StudioConfigurationError):
        check_bind_address(["uvicorn", "--host", "127.0.0.1"], {"NUMERIA_MULTI_USER": "1"})


@pytest.mark.parametrize(
    "args,env",
    [
        (["--host", "0.0.0.0"], {}),
        (["--host", "127.0.0.1"], {"NUMERIA_MULTI_USER": "1"}),
    ],
    ids=["all-interfaces", "multi-user-mode"],
)
def test_uvicorn_refuses_to_start(args, env, tmp_path: Path) -> None:
    """Startup fails before uvicorn binds any socket (lifespan runs first)."""

    root = fx.build(tmp_path / "fix-repo")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    result = _start_backend(
        {"NUMERIA_CANON_ROOT": str(root), **env},
        ["-m", "uvicorn", "app.main:app", *args, "--port", str(port), "--lifespan", "on"],
    )
    assert result.returncode != 0
    assert "StudioConfigurationError" in result.stderr or "startup failed" in result.stderr.lower()


def test_a_request_arriving_on_a_non_loopback_address_is_refused(synthetic_repo) -> None:
    client = TestClient(app, base_url="http://192.168.1.5:8001")
    response = client.get("/api/graph/summary", headers={"Host": "127.0.0.1:8001"})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "cross_site_refused"


# ---------------------------------------------------------------- C4


def test_only_placeholder_doubles_can_run_in_tests() -> None:
    from numeria_forge.testing.no_spend import PROVIDER_DOUBLES, ready_provider_ids

    assert ready_provider_ids() <= PROVIDER_DOUBLES


def test_outbound_network_is_blocked_and_recorded() -> None:
    from numeria_forge.testing.no_spend import ExternalNetworkBlocked

    import conftest

    with pytest.raises(ExternalNetworkBlocked):
        socket.create_connection(("203.0.113.10", 443), timeout=1)
    with pytest.raises(ExternalNetworkBlocked):
        socket.getaddrinfo("api.openai.com", 443)
    assert len(conftest._NETWORK.take()) == 2  # consumed, so this test's own check passes


def test_a_real_provider_key_fails_the_run_at_start_up(tmp_path: Path) -> None:
    (tmp_path / "test_trivial.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (tmp_path / "conftest.py").write_text((BACKEND / "tests" / "conftest.py").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "synthetic_foundation.py").write_text(
        (BACKEND / "tests" / "synthetic_foundation.py").read_text(encoding="utf-8"), encoding="utf-8"
    )
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    env["OPENAI_API_KEY"] = "sk-fix-not-a-real-key"
    env["PYTHONPATH"] = os.pathsep.join([str(BACKEND), *[p for p in sys.path if p]])
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path)],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode != 0
    assert "OPENAI_API_KEY" in result.stdout + result.stderr
    assert "1 passed" not in result.stdout
