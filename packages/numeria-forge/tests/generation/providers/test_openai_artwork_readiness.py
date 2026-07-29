"""v1.6.3 -- "Real Provider Readiness". Tests for
`OpenAIArtworkProvider.readiness()` -- every one of its individual
checks (enabled, credentials, model, output_format, size) and the
diagnostic code each failure maps to. Never touches the network or
requires the `openai` package (mirrors every other OpenAI-provider
test in this suite -- see `test_openai_artwork_style.py`'s own
docstring)."""

from __future__ import annotations

import pytest

from numeria_forge.generation.config import GenerationConfig
from numeria_forge.generation.provider import DOMAIN_ARTWORK
from numeria_forge.generation.providers.openai_artwork import (
    OpenAIArtworkProvider,
    PROVIDER_ID,
    _is_valid_size,
)
from numeria_forge.generation.readiness import (
    CODE_CREDENTIALS_MISSING,
    CODE_MODEL_MISSING,
    CODE_OUTPUT_FORMAT_UNSUPPORTED,
    CODE_OUTPUT_SIZE_INVALID,
    CODE_PROVIDER_DISABLED,
)


def _config_with_settings(**settings: object) -> GenerationConfig:
    return GenerationConfig(provider_settings={DOMAIN_ARTWORK: {PROVIDER_ID: dict(settings)}})


def test_constructor_no_longer_raises_for_missing_api_key() -> None:
    """v1.6.3's own behavior change: a Foundation with no key must
    still be able to construct and register this provider, so
    `readiness()` can explain *why* it isn't ready instead of the
    provider not existing at all."""

    provider = OpenAIArtworkProvider(api_key=None)
    assert provider.provider_id == PROVIDER_ID


def test_readiness_with_no_key_and_no_config_is_not_ready() -> None:
    provider = OpenAIArtworkProvider(api_key=None)
    readiness = provider.readiness(config=None)

    assert readiness.credentials_available is False
    assert readiness.ready is False
    assert readiness.registered is True
    assert readiness.provider_kind == "real"
    codes = {d.code for d in readiness.diagnostics}
    assert CODE_CREDENTIALS_MISSING in codes


def test_readiness_display_name_is_never_the_raw_provider_id() -> None:
    """Spec section 6: the provider card must never use the raw
    provider id as its primary label."""

    provider = OpenAIArtworkProvider(api_key="sk-test-not-real")
    readiness = provider.readiness(config=None)
    assert readiness.display_name == "OpenAI GPT Image"
    assert readiness.display_name != readiness.provider_id


def test_readiness_never_exposes_the_api_key_value() -> None:
    """Security requirement, checked directly: the literal key string
    passed to the constructor must not appear anywhere in the
    readiness report -- not in `display_name`, not in any diagnostic
    message, not stashed on the dataclass under another name."""

    secret = "sk-super-secret-value-should-never-leak"
    provider = OpenAIArtworkProvider(api_key=secret)
    readiness = provider.readiness(config=None)

    assert secret not in readiness.display_name
    assert secret not in readiness.provider_id
    for diagnostic in readiness.diagnostics:
        assert secret not in diagnostic.message
    assert not hasattr(readiness, "api_key")
    assert not hasattr(readiness, "credentials")


def test_readiness_ready_when_key_present_and_no_config() -> None:
    """With a key and no numeria.yaml overrides at all, every default
    (model=gpt-image-1, no explicit output_format/size) is valid, so
    the provider is fully ready."""

    provider = OpenAIArtworkProvider(api_key="sk-test-not-real")
    readiness = provider.readiness(config=None)

    assert readiness.ready is True
    assert readiness.enabled is True
    assert readiness.configuration_valid is True
    assert readiness.diagnostics == ()


def test_readiness_disabled_via_config() -> None:
    provider = OpenAIArtworkProvider(api_key="sk-test-not-real")
    config = _config_with_settings(enabled=False)
    readiness = provider.readiness(config=config)

    assert readiness.enabled is False
    assert readiness.ready is False
    codes = {d.code for d in readiness.diagnostics}
    assert CODE_PROVIDER_DISABLED in codes


def test_readiness_model_missing_when_configured_blank() -> None:
    provider = OpenAIArtworkProvider(api_key="sk-test-not-real")
    config = _config_with_settings(model="   ")
    readiness = provider.readiness(config=config)

    assert readiness.configuration_valid is False
    assert readiness.ready is False
    codes = {d.code for d in readiness.diagnostics}
    assert CODE_MODEL_MISSING in codes


def test_readiness_output_format_unsupported() -> None:
    provider = OpenAIArtworkProvider(api_key="sk-test-not-real")
    config = _config_with_settings(output_format="jpeg")
    readiness = provider.readiness(config=config)

    assert readiness.configuration_valid is False
    assert readiness.ready is False
    codes = {d.code for d in readiness.diagnostics}
    assert CODE_OUTPUT_FORMAT_UNSUPPORTED in codes


def test_readiness_output_format_png_is_valid() -> None:
    provider = OpenAIArtworkProvider(api_key="sk-test-not-real")
    config = _config_with_settings(output_format="PNG")  # case-insensitive
    readiness = provider.readiness(config=config)

    assert readiness.ready is True


def test_readiness_output_size_invalid() -> None:
    provider = OpenAIArtworkProvider(api_key="sk-test-not-real")
    config = _config_with_settings(size="not-a-size")
    readiness = provider.readiness(config=config)

    assert readiness.configuration_valid is False
    assert readiness.ready is False
    codes = {d.code for d in readiness.diagnostics}
    assert CODE_OUTPUT_SIZE_INVALID in codes


def test_readiness_output_size_valid() -> None:
    provider = OpenAIArtworkProvider(api_key="sk-test-not-real")
    config = _config_with_settings(size="1024x1536")
    readiness = provider.readiness(config=config)

    assert readiness.ready is True


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        ("1024x1024", True),
        ("1536x1024", True),
        ("square", False),
        ("1024", False),
        ("0x0", False),
        ("-1x100", False),
        ("100x-1", False),
        ("100x100x100", False),
    ],
)
def test_is_valid_size_helper(size: str, expected: bool) -> None:
    assert _is_valid_size(size) is expected


def test_readiness_accumulates_multiple_diagnostics_at_once() -> None:
    """Several problems at once (no key, disabled, bad size) all show
    up as distinct diagnostics -- a producer sees every reason, not
    just the first one found."""

    provider = OpenAIArtworkProvider(api_key=None)
    config = _config_with_settings(enabled=False, size="bogus")
    readiness = provider.readiness(config=config)

    codes = {d.code for d in readiness.diagnostics}
    assert CODE_CREDENTIALS_MISSING in codes
    assert CODE_PROVIDER_DISABLED in codes
    assert CODE_OUTPUT_SIZE_INVALID in codes
    assert readiness.ready is False


def test_readiness_provider_id_always_matches_own_id() -> None:
    provider = OpenAIArtworkProvider(api_key="sk-test-not-real")
    readiness = provider.readiness(config=None)
    assert readiness.provider_id == PROVIDER_ID == "openai-artwork"
    for diagnostic in readiness.diagnostics:
        assert diagnostic.provider_id == PROVIDER_ID
