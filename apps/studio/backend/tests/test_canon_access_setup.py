"""A0 local Canon access setup: synthetic fixtures only."""

from __future__ import annotations

import pytest
import yaml
from fastapi.testclient import TestClient

import synthetic_foundation as fx
from app.main import app
from numeria_forge.canon_access import inspect_canon_access


def _state(root):
    knowledge = root / "knowledge"
    return {
        str(path.relative_to(root)): path.read_bytes()
        for folder in (knowledge, root / "canon-integrity")
        if folder.exists()
        for path in folder.rglob("*")
        if path.is_file() and path.name != ".write.lock"
    }


def test_access_check_reports_synthetic_setup_without_mutating(synthetic_repo):
    before = _state(synthetic_repo)
    report = inspect_canon_access(synthetic_repo / "knowledge")
    assert report.ready
    assert report.configured_workspace == fx.FIX_WORKSPACE
    assert any(member["role"] == "owner" for member in report.owner_members)
    assert _state(synthetic_repo) == before


def test_unconfigured_workspace_refuses_canon_write_with_503_and_no_changes(
    synthetic_repo, signed_in
):
    manifest = synthetic_repo / "numeria.yaml"
    data = yaml.safe_load(manifest.read_text())
    data.pop("canon")
    manifest.write_text(yaml.safe_dump(data, sort_keys=False))
    report = inspect_canon_access(synthetic_repo / "knowledge")
    assert not report.ready

    client = signed_in(TestClient(app), fx.FIX_OWNER)
    before = _state(synthetic_repo)
    response = client.post(
        "/api/creator/characters/publish",
        json={
            "name": "FIX blocked character",
            "role": "FIX role",
            "summary": "FIX synthetic summary",
            "personality": [],
            "power": "FIX power",
            "educational_mission": "FIX mission",
        },
    )
    assert response.status_code == 503, response.text
    assert response.json()["detail"]["code"] == "canon_access_not_configured"
    assert _state(synthetic_repo) == before


def test_first_owner_bootstrap_is_refused_by_api(synthetic_repo):
    membership_dir = synthetic_repo / "knowledge" / "memberships"
    for path in membership_dir.glob("*/entity.yaml"):
        path.unlink()
        path.parent.rmdir()

    before = _state(synthetic_repo)
    # A-1: the Canon write guard runs first. Signed out -> 401; signed in,
    # the workspace has no owner, so Canon access isn't set up -> 503.
    # Either way the API can't bootstrap (A11), and nothing changes.
    response = TestClient(app).post(
        f"/api/workspaces/{fx.FIX_WORKSPACE}/members",
        json={"user": fx.FIX_OWNER, "role": "owner"},
    )
    assert response.status_code == 401, response.text
    assert response.json()["detail"]["code"] == "sign_in_required"
    client = TestClient(app)
    login = client.post("/api/auth/login", json={"identifier": fx.FIX_OWNER})
    assert login.status_code == 200, login.text
    from app.services.session import SESSION_COOKIE_NAME

    client.cookies.set(SESSION_COOKIE_NAME, login.cookies.get(SESSION_COOKIE_NAME))
    response = client.post(
        f"/api/workspaces/{fx.FIX_WORKSPACE}/members",
        json={"user": fx.FIX_OWNER, "role": "owner"},
    )
    assert response.status_code == 503, response.text
    assert response.json()["detail"]["code"] == "canon_access_not_configured"
    assert _state(synthetic_repo) == before


READ_ROUTES = (
    "/api/graph/entities",
    "/api/graph/integrity",
    "/api/compiler/canon-tree",
    f"/api/workspaces/{fx.FIX_WORKSPACE}/members",
)


def _break_setup(root, how):
    manifest = root / "numeria.yaml"
    data = yaml.safe_load(manifest.read_text())
    if how == "unset":
        data.pop("canon")
    else:
        data["canon"] = {"governing_workspace": "NUM-WS-999999"}
    manifest.write_text(yaml.safe_dump(data, sort_keys=False))


@pytest.mark.parametrize("how", ["unset", "missing_workspace"])
def test_reads_still_work_while_writes_are_refused(synthetic_repo, signed_in, how):
    """A0 / §5.2 4a: incomplete setup refuses Canon writes, not reads."""

    _break_setup(synthetic_repo, how)
    assert not inspect_canon_access(synthetic_repo / "knowledge").ready
    client = signed_in(TestClient(app), fx.FIX_OWNER)
    before = _state(synthetic_repo)

    for route in READ_ROUTES:
        response = client.get(route)
        assert response.status_code == 200, f"{route}: {response.status_code} {response.text}"

    write = client.post(
        "/api/creator/characters/publish",
        json={
            "name": "FIX blocked character",
            "role": "FIX role",
            "summary": "FIX synthetic summary",
            "personality": [],
            "power": "FIX power",
            "educational_mission": "FIX mission",
        },
    )
    assert write.status_code == 503, write.text
    assert write.json()["detail"]["code"] == "canon_access_not_configured"
    assert _state(synthetic_repo) == before


def test_no_http_route_can_perform_the_fresh_install_bootstrap():
    """A12: `forge canon access bootstrap` is CLI-only."""

    from pathlib import Path

    paths = [getattr(route, "path", "") for route in app.routes]
    assert not [p for p in paths if "bootstrap" in p.lower()], paths

    backend_app = Path(__file__).resolve().parents[1] / "app"
    offenders = [
        str(path)
        for path in backend_app.rglob("*.py")
        if "setup_fresh_bootstrap" in path.read_text(encoding="utf-8")
        or "access_bootstrap" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []
