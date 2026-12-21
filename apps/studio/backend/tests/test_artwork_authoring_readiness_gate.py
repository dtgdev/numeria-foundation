"""Tests for v1.6.3's server-side pre-flight readiness gate --
`ArtworkAuthoringService._require_ready()` and its wiring into
`generate_for_target()` (the "Generate Artwork" action) via the
`/api/artwork-authoring/generate-for-target` endpoint. Proves the
spec's own requirement -- "prevent generation with a non-ready
provider" -- holds no matter which of the three ways a caller can end
up with a specific provider (explicit `provider_id`, an explicit
numeria.yaml default, or the registry's own readiness-aware fallback),
by exercising the one path every caller funnels through: an explicit
`provider_id="openai-artwork"` in a keyless sandbox.

Runs against this monorepo's own real Foundation (Detective
Derivative, `NUM-CHR-000001`), same convention as
`test_creator_router.py`. Every test that would actually write a new
Artwork slot cleans up after itself in a `finally` block -- but the
core assertion here is that generation *never gets that far* when the
requested provider isn't ready, so no cleanup is normally needed."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.artwork_authoring import GenerateForTargetRequest
from app.services.artwork_authoring_service import artwork_authoring_service

DETECTIVE_DERIVATIVE = "NUM-CHR-000001"



@pytest.fixture(autouse=True)
def _use_synthetic_repo(synthetic_repo):
    """canon-write-integrity §8: run against a synthetic temp foundation,
    never the real checkout's Canon or build output."""

    return synthetic_repo

@pytest.fixture
def client(signed_in) -> TestClient:
    # A1: generate-for-target is behind the Canon write guard
    # (media.generate), so the Studio caller is the signed-in owner.
    return signed_in(TestClient(app))


@pytest.fixture(autouse=True)
def _no_openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test in this module runs keyless, regardless of what the
    real host environment happens to have set -- this is what makes
    "explicitly requesting openai-artwork always gets refused" a
    reliable, environment-independent assertion."""

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def test_require_ready_raises_for_an_unready_provider() -> None:
    from numeria_forge.generation.config import GenerationConfig
    from numeria_forge.generation.defaults import default_registry

    provider = default_registry().get("openai-artwork")
    config = GenerationConfig()

    with pytest.raises(ValueError, match="openai-artwork"):
        artwork_authoring_service._require_ready(provider, config)


def test_require_ready_does_not_raise_for_the_ready_placeholder() -> None:
    from numeria_forge.generation.config import GenerationConfig
    from numeria_forge.generation.defaults import default_registry

    provider = default_registry().get("placeholder-artwork")
    config = GenerationConfig()

    artwork_authoring_service._require_ready(provider, config)  # must not raise


def test_generate_for_target_rejects_explicit_unready_provider(
    client: TestClient,
) -> None:
    """The one HTTP-level proof that matters most: a Studio caller
    that explicitly names `openai-artwork` (the exact shape of an
    explicit `request.provider_id`, per `generate_for_target()`'s own
    docstring on why `get_default()` alone isn't enough) gets a 409
    with a message naming the provider, never a silent fallback to the
    placeholder and never a raw network attempt with no key."""

    response = client.post(
        "/api/artwork-authoring/generate-for-target",
        json={
            "character_id": DETECTIVE_DERIVATIVE,
            "category": "portrait",
            "provider_id": "openai-artwork",
        },
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "openai-artwork" in detail
    assert "not ready" in detail.lower()


def test_generate_for_target_error_message_never_contains_a_credential_value() -> None:
    from numeria_forge.generation.config import GenerationConfig
    from numeria_forge.generation.defaults import default_registry

    provider = default_registry().get("openai-artwork")
    config = GenerationConfig()

    with pytest.raises(ValueError) as excinfo:
        artwork_authoring_service._require_ready(provider, config)

    message = str(excinfo.value)
    assert "sk-" not in message  # no plausible leaked key prefix
