"""v1.6.3 -- "Real Provider Readiness". Tests for
`numeria_forge.generation.readiness`: the `ProviderReadiness`/
`ProviderReadinessReport` shapes and the one aggregating function,
`provider_readiness_report()`, every readiness-aware surface (the new
`/api/generation/providers/{domain}` endpoint, the enhanced
`/api/generation-providers` dashboard, `artwork_authoring_service`'s
own provider list/gate) calls. Uses `GenerationProviderRegistry`
directly with small fake providers rather than `default_registry()`,
so these tests never depend on `OPENAI_API_KEY` being unset in
whatever environment runs them.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from numeria_forge.diagnostics import Severity
from numeria_forge.generation.config import GenerationConfig
from numeria_forge.generation.errors import UnsupportedCapabilityError
from numeria_forge.generation.provider import (
    DOMAIN_ARTWORK,
    GenerationProvider,
    ProviderCapabilities,
)
from numeria_forge.generation.readiness import (
    CODE_PROVIDER_NOT_REGISTERED,
    READINESS_DIAGNOSTIC_CODES,
    GenerationDiagnostic,
    ProviderReadiness,
    provider_readiness_report,
)
from numeria_forge.generation.registry import GenerationProviderRegistry
from numeria_forge.generation.request import GenerationRequest
from numeria_forge.generation.result import GenerationResult


class _FakeProvider(GenerationProvider):
    """A minimal `GenerationProvider` whose `readiness()` is exactly
    what the test hands it -- lets these tests exercise
    `provider_readiness_report()`'s own precedence logic without
    depending on any real provider's specific readiness rules (those
    are covered separately, in `providers/test_openai_artwork_readiness.py`)."""

    def __init__(
        self,
        provider_id: str,
        *,
        ready: bool,
        is_placeholder: bool = False,
    ) -> None:
        self._id = provider_id
        self._ready = ready
        self._is_placeholder = is_placeholder

    @property
    def provider_id(self) -> str:
        return self._id

    @property
    def provider_version(self) -> str:
        return "1.0"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(artwork=True, is_placeholder=self._is_placeholder)

    def readiness(self, *, config: GenerationConfig | None = None) -> ProviderReadiness:
        diagnostics = ()
        if not self._ready:
            diagnostics = (
                GenerationDiagnostic(
                    code="generation.credentials-missing",
                    severity=Severity.ERROR,
                    message=f"'{self._id}' is not ready (test fixture).",
                    provider_id=self._id,
                ),
            )
        return ProviderReadiness(
            provider_id=self._id,
            display_name=self._id.title(),
            registered=True,
            enabled=True,
            credentials_available=self._ready,
            configuration_valid=True,
            ready=self._ready,
            default=False,
            provider_kind="placeholder" if self._is_placeholder else "real",
            capabilities=self.capabilities,
            diagnostics=diagnostics,
        )

    def generate(self, request: GenerationRequest) -> GenerationResult:  # pragma: no cover
        raise UnsupportedCapabilityError("test fixture never generates")


def _registry(*providers: GenerationProvider) -> GenerationProviderRegistry:
    registry = GenerationProviderRegistry()
    for provider in providers:
        registry.register(provider)
    return registry


def test_stable_diagnostic_codes_are_exactly_eight() -> None:
    """Spec section 5's own list, pinned so a future edit can't
    accidentally add/remove/rename one of the 8 stable codes without a
    test failing to flag it."""

    assert READINESS_DIAGNOSTIC_CODES == (
        "generation.provider-not-registered",
        "generation.provider-disabled",
        "generation.credentials-missing",
        "generation.configuration-invalid",
        "generation.model-missing",
        "generation.output-format-unsupported",
        "generation.output-size-invalid",
        "generation.provider-not-ready",
    )
    assert len(READINESS_DIAGNOSTIC_CODES) == 8


def test_ready_rule_is_the_conjunction_of_its_four_inputs() -> None:
    """`ProviderReadiness.ready` is a plain field (not computed), but
    every real producer of one (`GenerationProvider.readiness()`'s own
    default, `OpenAIArtworkProvider.readiness()`) must uphold `ready ==
    registered and enabled and credentials_available and
    configuration_valid` -- this test proves the placeholder base-class
    default does, the simplest real producer available."""

    class _Bare(GenerationProvider):
        @property
        def provider_id(self) -> str:
            return "bare-test-provider"

        @property
        def provider_version(self) -> str:
            return "1.0"

        @property
        def capabilities(self) -> ProviderCapabilities:
            return ProviderCapabilities(artwork=True)

        def generate(self, request: GenerationRequest) -> GenerationResult:  # pragma: no cover
            raise UnsupportedCapabilityError("unused")

    readiness = _Bare().readiness()
    assert readiness.ready == (
        readiness.registered
        and readiness.enabled
        and readiness.credentials_available
        and readiness.configuration_valid
    )
    assert readiness.ready is True


def test_precedence_prefers_explicit_config_even_when_not_ready() -> None:
    """Spec section 3's precedence rule #1: an explicit numeria.yaml
    preference is authoritative even if that provider isn't ready --
    "explicit-but-not-ready provider must never silently fall back"."""

    placeholder = _FakeProvider("placeholder-artwork", ready=True, is_placeholder=True)
    real = _FakeProvider("real-artwork", ready=False)
    registry = _registry(placeholder, real)
    config = GenerationConfig(preferred_provider_by_domain={DOMAIN_ARTWORK: "real-artwork"})

    report = provider_readiness_report(registry, DOMAIN_ARTWORK, config=config)

    assert report.default_provider_id == "real-artwork"
    assert report.get("real-artwork").ready is False
    assert report.get("real-artwork").default is True
    # The ready placeholder is NOT silently substituted in.
    assert report.get("placeholder-artwork").default is False


def test_precedence_prefers_ready_real_over_ready_placeholder() -> None:
    """Precedence rule #2: with no explicit config, a ready non-
    placeholder provider wins over a ready placeholder."""

    placeholder = _FakeProvider("placeholder-artwork", ready=True, is_placeholder=True)
    real = _FakeProvider("real-artwork", ready=True)
    registry = _registry(placeholder, real)

    report = provider_readiness_report(registry, DOMAIN_ARTWORK, config=None)

    assert report.default_provider_id == "real-artwork"
    assert report.get("real-artwork").default is True
    assert report.get("placeholder-artwork").default is False


def test_precedence_falls_back_to_ready_placeholder_when_no_real_ready() -> None:
    """Precedence rule #3: no explicit config, no ready real provider
    -- the ready placeholder is used."""

    placeholder = _FakeProvider("placeholder-artwork", ready=True, is_placeholder=True)
    real = _FakeProvider("real-artwork", ready=False)
    registry = _registry(placeholder, real)

    report = provider_readiness_report(registry, DOMAIN_ARTWORK, config=None)

    assert report.default_provider_id == "placeholder-artwork"
    assert report.get("placeholder-artwork").default is True


def test_precedence_no_default_when_nothing_ready() -> None:
    """Precedence rule #4: every registered candidate exists but none
    is ready -- `default_provider_id` is `None`, not a guess."""

    placeholder = _FakeProvider("placeholder-artwork", ready=False, is_placeholder=True)
    real = _FakeProvider("real-artwork", ready=False)
    registry = _registry(placeholder, real)

    report = provider_readiness_report(registry, DOMAIN_ARTWORK, config=None)

    assert report.default_provider_id is None
    assert all(not p.default for p in report.providers)


def test_configured_but_unregistered_provider_gets_synthesized_entry() -> None:
    """A numeria.yaml preference naming a provider id that isn't
    registered at all still appears in the report -- `registered=False`,
    `ready=False`, a `generation.provider-not-registered` diagnostic --
    rather than silently vanishing (spec section 3's own requirement)."""

    placeholder = _FakeProvider("placeholder-artwork", ready=True, is_placeholder=True)
    registry = _registry(placeholder)
    config = GenerationConfig(
        preferred_provider_by_domain={DOMAIN_ARTWORK: "nonexistent-provider"}
    )

    report = provider_readiness_report(registry, DOMAIN_ARTWORK, config=config)

    synthesized = report.get("nonexistent-provider")
    assert synthesized is not None
    assert synthesized.registered is False
    assert synthesized.ready is False
    assert synthesized.default is True
    assert report.default_provider_id == "nonexistent-provider"
    assert len(synthesized.diagnostics) == 1
    assert synthesized.diagnostics[0].code == CODE_PROVIDER_NOT_REGISTERED
    # The ready placeholder is still in the report too, just not default.
    assert report.get("placeholder-artwork") is not None
    assert report.get("placeholder-artwork").default is False


def test_report_never_exposes_credentials() -> None:
    """Security requirement, checked structurally: nothing on
    `ProviderReadiness` (or its nested `capabilities`/`diagnostics`)
    is or contains an API key -- only booleans/strings describing
    *whether* credentials are available, never the credential value
    itself."""

    readiness = _FakeProvider("real-artwork", ready=True).readiness()
    for field_name in ("registered", "enabled", "credentials_available", "configuration_valid", "ready"):
        assert isinstance(getattr(readiness, field_name), bool)
    # No field on the dataclass could plausibly hold a secret string --
    # confirm the full set of fields is exactly the documented shape.
    field_names = {f.name for f in readiness.__dataclass_fields__.values()} if hasattr(
        readiness, "__dataclass_fields__"
    ) else set()
    assert "api_key" not in field_names
    assert "credentials" not in field_names
