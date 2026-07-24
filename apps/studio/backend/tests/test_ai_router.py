"""Integration tests for `/api/ai/*` (v0.31.0 -- "Studio Integration",
Phase 3: AI-Assisted Authoring).

This suite runs without `ANTHROPIC_API_KEY` set, matching a normal CI
environment and this session's own sandbox -- so it never makes a real
model call. It proves three things instead:

1. `/api/ai/status` correctly reports "not configured" and says why,
   rather than the frontend having to guess from a failed POST.
2. `/api/ai/draft` maps "not configured" to a 503 (not a 500) with a
   clear detail message.
3. The router <-> `ai_assist_service` <-> `AiDraftResponse` wiring and
   JSON serialization are correct end to end, proven by monkeypatching
   `ai_assist_service.generate_draft` with a canned response -- the one
   thing this suite *can't* prove in this environment is that a real
   Anthropic API call succeeds; see docs/architecture/AI_ARCHITECTURE.md
   and the module docstring on `ai_assist_service.py` for why that's a
   deliberate, documented limitation rather than an oversight.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.ai import AiDraftResponse
from app.services.ai_assist_service import ai_assist_service


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test in this file runs as if AI drafting were unconfigured
    unless it explicitly monkeypatches around that -- don't let a
    developer's own shell environment (a real ANTHROPIC_API_KEY) change
    what this suite proves."""

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def test_ai_status_reports_not_configured_without_an_api_key(
    client: TestClient,
) -> None:
    response = client.get("/api/ai/status")

    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert body["model"] is None
    assert "ANTHROPIC_API_KEY" in body["detail"]


def test_ai_draft_returns_503_without_an_api_key(client: TestClient) -> None:
    response = client.post(
        "/api/ai/draft",
        json={
            "entity_type": "Character",
            "brief": "A hero who explores fractions through baking.",
            "partial": {},
        },
    )

    assert response.status_code == 503
    assert "ANTHROPIC_API_KEY" in response.json()["detail"]


def test_ai_draft_rejects_an_unknown_entity_type(client: TestClient) -> None:
    response = client.post(
        "/api/ai/draft",
        json={
            "entity_type": "Lesson",
            "brief": "Anything.",
            "partial": {},
        },
    )

    # Rejected by AiDraftRequest's Literal["Character", "Concept",
    # "Scene", "Relationship"] before it ever reaches the service --
    # FastAPI/Pydantic request validation, a 422.
    assert response.status_code == 422


def test_ai_draft_success_path_is_wired_correctly(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stands in for a real Anthropic call this environment can't make:
    monkeypatches `ai_assist_service.generate_draft` with a canned
    `AiDraftResponse` and proves the router forwards the request
    correctly and serializes the response correctly."""

    captured: dict[str, object] = {}

    def fake_generate_draft(
        *, entity_type: str, brief: str, partial: dict
    ) -> AiDraftResponse:
        captured["entity_type"] = entity_type
        captured["brief"] = brief
        captured["partial"] = partial

        return AiDraftResponse(
            draft={"name": "Captain Chain Rule", "role": "Hero"},
            rationale="Grounded in NUM-CHR-000001's existing tone.",
            context_entities=["NUM-CHR-000001"],
        )

    monkeypatch.setattr(
        ai_assist_service, "generate_draft", fake_generate_draft
    )

    response = client.post(
        "/api/ai/draft",
        json={
            "entity_type": "Character",
            "brief": "A hero who explores fractions through baking.",
            "partial": {"name": ""},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["draft"] == {"name": "Captain Chain Rule", "role": "Hero"}
    assert body["rationale"] == "Grounded in NUM-CHR-000001's existing tone."
    assert body["context_entities"] == ["NUM-CHR-000001"]

    assert captured["entity_type"] == "Character"
    assert captured["brief"] == "A hero who explores fractions through baking."
    assert captured["partial"] == {"name": ""}


def test_ai_draft_maps_a_generation_failure_to_502(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing_generate_draft(**_kwargs: object) -> AiDraftResponse:
        raise RuntimeError("AI draft generation failed: simulated API error")

    monkeypatch.setattr(
        ai_assist_service, "generate_draft", failing_generate_draft
    )

    response = client.post(
        "/api/ai/draft",
        json={
            "entity_type": "Concept",
            "brief": "A concept about symmetry.",
            "partial": {},
        },
    )

    assert response.status_code == 502
    assert "simulated API error" in response.json()["detail"]
