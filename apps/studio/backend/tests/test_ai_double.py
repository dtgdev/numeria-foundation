"""AI providers in tests are a local stand-in (Canon Write Access
Hardening C4). Synthetic data only.

Every Studio AI route is exercised end to end with the Anthropic
stand-in from ``numeria_forge.testing.ai_double``: each call must reach
the stand-in, succeed, and contact no external host (the suite-wide
network guard asserts that after every test). A real key is refused by
the stand-in and by the start-up key check.
"""

from __future__ import annotations

import sys

import pytest
from fastapi.testclient import TestClient

import synthetic_foundation as fx
from app.main import app
from numeria_forge.testing import ai_double
from numeria_forge.testing.no_spend import provider_keys_present


@pytest.fixture
def ai(monkeypatch, synthetic_repo, signed_in) -> TestClient:
    monkeypatch.setenv("ANTHROPIC_API_KEY", ai_double.TEST_DOUBLE_KEY)
    ai_double.CALLS.clear()
    ai_double.OVERRIDES.clear()
    yield signed_in(TestClient(app), fx.FIX_OWNER)
    ai_double.OVERRIDES.clear()


def test_the_anthropic_module_is_the_stand_in_for_the_whole_run() -> None:
    import anthropic

    assert getattr(anthropic, "__numeria_test_double__", False) is True
    assert sys.modules["anthropic"] is anthropic
    with pytest.raises(RuntimeError, match="refusing a real key"):
        anthropic.Anthropic(api_key="sk-ant-fix-looks-real")


def test_the_sentinel_key_is_not_treated_as_a_real_key() -> None:
    assert provider_keys_present({"ANTHROPIC_API_KEY": ai_double.TEST_DOUBLE_KEY}) == []
    assert provider_keys_present({"ANTHROPIC_API_KEY": "sk-ant-fix-looks-real"}) == ["ANTHROPIC_API_KEY"]


def _one_call_to_the_stand_in() -> dict:
    assert len(ai_double.CALLS) >= 1, "the route didn't reach the AI stand-in"
    return ai_double.CALLS[-1]


def test_ai_draft_uses_the_stand_in(ai: TestClient) -> None:
    response = ai.post("/api/ai/draft", json={
        "entity_type": "Character", "brief": "A synthetic hero who counts stars.", "partial": {},
    })
    assert response.status_code == 200, response.text
    assert response.json()["draft"]
    assert _one_call_to_the_stand_in()["tool_choice"]["type"] == "tool"


def test_scene_assist_uses_the_stand_in(ai: TestClient) -> None:
    response = ai.post("/api/scenes/NUM-SCN-000001/assist", json={"field": "learning.learning_objective"})
    assert response.status_code == 200, response.text
    _one_call_to_the_stand_in()


def test_story_blueprint_uses_the_stand_in(ai: TestClient) -> None:
    # The service refuses IDs that aren't real Canon, so name synthetic ones.
    ai_double.OVERRIDES["draft_story_blueprint"] = {"hero_id": "NUM-CHR-000001", "primary_concept_id": "NUM-CON-000001"}
    response = ai.post("/api/story-architect/blueprint", json={
        "brief": "A synthetic story about counting stars on a hill.", "hero_id": "NUM-CHR-000001",
    })
    assert response.status_code == 200, response.text
    _one_call_to_the_stand_in()


def test_story_alignment_uses_the_stand_in(ai: TestClient) -> None:
    from app.models.story_architect import StoryAlignmentRequest

    body = ai_double.value_for(StoryAlignmentRequest.model_json_schema())
    body["alignment_mode"] = "preserve"
    response = ai.post("/api/story-architect/align", json=body)
    assert response.status_code == 200, response.text
    _one_call_to_the_stand_in()


def test_without_the_key_ai_routes_refuse_before_any_call(synthetic_repo, signed_in, monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    ai_double.CALLS.clear()
    client = signed_in(TestClient(app), fx.FIX_OWNER)
    response = client.post("/api/ai/draft", json={"entity_type": "Character", "brief": "A synthetic hero.", "partial": {}})
    assert response.status_code in (409, 503), response.text
    assert ai_double.CALLS == []
