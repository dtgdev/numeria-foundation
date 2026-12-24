"""The request body never names the actor (Canon Write Access Hardening A7,
§5.2 item 4). Synthetic data only.

Every route that records a person takes it from the Canon write guard's
session identity -- unverified in Goal A -- and ignores the body. The
service layer is replaced by a recorder here, so the tests see exactly
what the router passes down; the forge tests check that what gets written
is marked ``local-unverified``.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import synthetic_foundation as fx
from app.main import app


@pytest.fixture
def owner(synthetic_repo, signed_in) -> TestClient:
    return signed_in(TestClient(app), fx.FIX_OWNER)


class _Stop(Exception):
    pass


def _recorder(calls: list, *names):
    def record(*args, **kwargs):
        calls.append((args, kwargs))
        raise _Stop()

    return record


def _send_and_capture(client, monkeypatch, target, attr, method, path, body):
    calls: list = []
    monkeypatch.setattr(target, attr, _recorder(calls))
    with pytest.raises(_Stop):
        client.request(method, path, json=body)
    assert len(calls) == 1
    return calls[0]


def test_production_job_approver_is_the_session(owner, monkeypatch) -> None:
    import app.routers.production_jobs as router

    args, kwargs = _send_and_capture(
        owner, monkeypatch, router, "create_production_job",
        "POST", "/api/productions/FIX-PROD-000001/jobs",
        {"action_id": "FIX-ACTION", "approved_by": fx.FIX_EDITOR},
    )
    assert kwargs["approved_by"] == fx.FIX_OWNER


def test_release_is_recorded_as_the_session(owner, monkeypatch) -> None:
    import app.routers.production_studio as router

    args, kwargs = _send_and_capture(
        owner, monkeypatch, router, "release_production",
        "POST", "/api/production-studio/productions/FIX-PROD-000001/release",
        {"version": "1.0", "released_by": fx.FIX_EDITOR},
    )
    assert args == ("FIX-PROD-000001", "1.0", fx.FIX_OWNER)


def test_release_no_longer_requires_a_released_by_field(owner, monkeypatch) -> None:
    import app.routers.production_studio as router

    args, _ = _send_and_capture(
        owner, monkeypatch, router, "release_production",
        "POST", "/api/production-studio/productions/FIX-PROD-000001/release", {"version": "1.0"},
    )
    assert args[2] == fx.FIX_OWNER


def test_dna_approval_and_revision_are_recorded_as_the_session(owner, monkeypatch) -> None:
    from app.services.character_dna_service import character_dna_service

    _, kwargs = _send_and_capture(
        owner, monkeypatch, character_dna_service, "approve_character_dna",
        "POST", "/api/character-dna/FIX-DNA-000001/approve", {"approved_by": fx.FIX_EDITOR},
    )
    assert kwargs["approved_by"] == fx.FIX_OWNER
    _, kwargs = _send_and_capture(
        owner, monkeypatch, character_dna_service, "create_dna_revision",
        "POST", "/api/character-dna/FIX-DNA-000001/create-revision", {"approved_by": fx.FIX_EDITOR},
    )
    assert kwargs["approved_by"] == fx.FIX_OWNER


def test_appearance_approval_is_recorded_as_the_session(owner, monkeypatch) -> None:
    from app.services.character_appearance_service import character_appearance_service

    _, kwargs = _send_and_capture(
        owner, monkeypatch, character_appearance_service, "approve_character_appearance",
        "POST", "/api/character-appearance/appearances/FIX-APP-000001/approve", {"approved_by": fx.FIX_EDITOR},
    )
    assert kwargs["approved_by"] == fx.FIX_OWNER


def test_the_guard_marks_the_request_local_unverified(owner, monkeypatch) -> None:
    """What the forge write functions see while handling the request."""

    import app.routers.production_studio as router
    from numeria_forge.attribution import current_identity

    seen: list = []

    def record(*args, **kwargs):
        seen.append(current_identity())
        raise _Stop()

    monkeypatch.setattr(router, "release_production", record)
    with pytest.raises(_Stop):
        owner.post("/api/production-studio/productions/FIX-PROD-000001/release", json={"version": "1.0"})
    assert seen == ["local-unverified"]


def test_canon_access_endpoint_reports_the_sessions_capabilities(synthetic_repo, signed_in) -> None:
    """C3: the Studio's source for "Sign in to make changes" and
    "You don't have permission to ..." -- read-only."""

    anonymous = TestClient(app).get("/api/auth/canon-access").json()
    assert anonymous == {
        "signed_in": False, "ready": True, "governing_workspace": fx.FIX_WORKSPACE,
        "capabilities": [], "identity": None, "signed_in_with": None,
    }
    owner = signed_in(TestClient(app), fx.FIX_OWNER).get("/api/auth/canon-access").json()
    assert owner["capabilities"] == ["canon.write", "media.generate", "media.approve", "media.publish", "members.manage"]
    assert owner["identity"] == "local-unverified"
    assert owner["signed_in_with"] == "id-only"
    viewer = signed_in(TestClient(app), fx.FIX_VIEWER).get("/api/auth/canon-access").json()
    assert viewer["signed_in"] and viewer["capabilities"] == []
