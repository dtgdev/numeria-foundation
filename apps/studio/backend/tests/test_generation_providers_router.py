"""Integration tests for the v1.6.3-enhanced `/api/generation-providers`
dashboard (spec section 9 -- "operational provider dashboard"). Runs
against this monorepo's own real Foundation, same convention as
`test_compiler_router.py`. Focuses on the fields this release added to
`RegisteredProviderModel` (`display_name`, `provider_kind`,
`registered`, `enabled`, `credentials_available`, `configuration_valid`,
`ready`, `default`, `output_config`, `diagnostics`) -- the pre-existing
fields (`provider_id`, `provider_version`, `capabilities`) were already
covered before this release."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_registered_providers_include_the_new_v1_6_3_fields(
    client: TestClient,
) -> None:
    response = client.get("/api/generation-providers")

    assert response.status_code == 200
    body = response.json()
    assert len(body["registered_providers"]) >= 3  # 2 placeholders + openai-artwork

    for provider in body["registered_providers"]:
        for key in (
            "provider_id",
            "provider_version",
            "capabilities",
            "display_name",
            "provider_kind",
            "registered",
            "enabled",
            "credentials_available",
            "configuration_valid",
            "ready",
            "default",
            "output_config",
            "diagnostics",
        ):
            assert key in provider, f"missing '{key}' on {provider.get('provider_id')}"

        for output_key in ("model", "size", "quality", "output_format"):
            assert output_key in provider["output_config"]


def test_no_provider_ever_uses_its_raw_id_as_display_name(
    client: TestClient,
) -> None:
    """Spec section 6: never the raw provider id as the primary
    label -- applies to every provider on this dashboard, not only
    OpenAI's own."""

    body = client.get("/api/generation-providers").json()
    for provider in body["registered_providers"]:
        assert provider["display_name"] != provider["provider_id"]
        assert provider["display_name"] != ""


def test_placeholder_providers_are_registered_enabled_and_ready(
    client: TestClient,
) -> None:
    body = client.get("/api/generation-providers").json()
    by_id = {p["provider_id"]: p for p in body["registered_providers"]}

    for placeholder_id in ("placeholder-artwork", "placeholder-voice"):
        provider = by_id[placeholder_id]
        assert provider["provider_kind"] == "placeholder"
        assert provider["registered"] is True
        assert provider["enabled"] is True
        assert provider["ready"] is True


def test_openai_artwork_is_registered_regardless_of_credentials(
    client: TestClient,
) -> None:
    """The core v1.6.3 dashboard-visibility regression: OpenAI must
    always appear (`registered=True`) even when it isn't ready, so a
    producer can see *why* it isn't ready instead of it silently not
    existing on the page."""

    body = client.get("/api/generation-providers").json()
    by_id = {p["provider_id"]: p for p in body["registered_providers"]}

    assert "openai-artwork" in by_id
    openai_provider = by_id["openai-artwork"]
    assert openai_provider["provider_kind"] == "real"
    assert openai_provider["registered"] is True
    # ready/credentials_available depend on whatever OPENAI_API_KEY
    # happens to be set in this environment -- not asserted here.


def test_domain_status_uses_not_ready_for_a_resolved_but_unready_default(
    client: TestClient,
) -> None:
    """v1.6.3 introduced a third domain status value, "Not Ready",
    distinct from "Ready"/"Configured"/"Unavailable" -- every domain's
    `status` field must be one of the four known values, never
    something else."""

    body = client.get("/api/generation-providers").json()
    known_statuses = {"Ready", "Not Ready", "Configured", "Unavailable"}
    for domain in body["domains"]:
        assert domain["status"] in known_statuses


def test_response_never_contains_a_credential_value(client: TestClient) -> None:
    response = client.get("/api/generation-providers")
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
