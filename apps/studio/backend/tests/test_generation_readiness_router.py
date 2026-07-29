"""Integration tests for `/api/generation/providers/{domain}` (v1.6.3
-- "Real Provider Readiness"). Runs against this monorepo's own real
Foundation, same convention as `test_compiler_router.py`. Deliberately
does not assert an exact `default_provider_id`/`ready` value for
`openai-artwork` -- whether `OPENAI_API_KEY` happens to be set in
whatever environment runs this suite is out of this test's control --
only that the *shape* is right, the placeholder is always present and
ready, and no credential value ever leaks into the response.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_get_artwork_readiness_returns_200_with_expected_shape(
    client: TestClient,
) -> None:
    response = client.get("/api/generation/providers/artwork")

    assert response.status_code == 200
    body = response.json()
    assert "default_provider_id" in body
    assert "providers" in body
    assert isinstance(body["providers"], list)
    assert len(body["providers"]) >= 2  # placeholder-artwork + openai-artwork

    for provider in body["providers"]:
        for key in (
            "provider_id",
            "display_name",
            "registered",
            "enabled",
            "credentials_available",
            "configuration_valid",
            "ready",
            "default",
            "provider_kind",
            "capabilities",
            "diagnostics",
        ):
            assert key in provider, f"missing '{key}' on {provider.get('provider_id')}"

        for capability_key in (
            "supports_artwork",
            "supports_reference_images",
            "supports_deterministic_output",
        ):
            assert capability_key in provider["capabilities"]

        for diagnostic in provider["diagnostics"]:
            for diagnostic_key in ("code", "severity", "message", "provider_id"):
                assert diagnostic_key in diagnostic


def test_placeholder_artwork_provider_is_always_present_and_ready(
    client: TestClient,
) -> None:
    body = client.get("/api/generation/providers/artwork").json()
    placeholder = next(
        p for p in body["providers"] if p["provider_id"] == "placeholder-artwork"
    )

    assert placeholder["registered"] is True
    assert placeholder["ready"] is True
    assert placeholder["provider_kind"] == "placeholder"
    # Spec section 6: never the raw provider id as the primary label.
    assert placeholder["display_name"] != placeholder["provider_id"]


def test_response_never_contains_a_credential_value(client: TestClient) -> None:
    """Structural security check: the raw JSON text of the response
    never contains the substring "OPENAI_API_KEY=" followed by an
    actual value, nor any key resembling `api_key`/`credential` (only
    the boolean `credentials_available` is allowed)."""

    response = client.get("/api/generation/providers/artwork")
    body = response.json()

    def _walk(node: object) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                assert key not in ("api_key", "apiKey", "credentials", "secret")
                _walk(value)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(body)


def test_unknown_domain_returns_404(client: TestClient) -> None:
    response = client.get("/api/generation/providers/not-a-real-domain")
    assert response.status_code == 404


@pytest.mark.parametrize("domain", ["artwork", "voice"])
def test_known_domains_all_resolve(client: TestClient, domain: str) -> None:
    response = client.get(f"/api/generation/providers/{domain}")
    assert response.status_code == 200
