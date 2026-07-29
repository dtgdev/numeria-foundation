"""Backend for `GET /api/generation/providers/{domain}` (v1.6.3 --
"Real Provider Readiness"). Thin, like `generation_providers_service.py`
before it: reads `numeria_forge.generation.defaults.default_registry()`
and `numeria_forge.generation.config.load_generation_config()`, then
delegates the actual precedence/readiness logic entirely to
`numeria_forge.generation.readiness.provider_readiness_report()` --
this module adds no readiness logic of its own, only the Pydantic
response shape and domain validation the Studio frontend needs.

Security note: this function never reads `OPENAI_API_KEY` (or any
other credential) itself, and never passes one through to the
response -- `ProviderReadiness.credentials_available` (a plain bool,
already computed by the provider's own `readiness()`) is the only
credential-adjacent fact that crosses this boundary. See
`app/models/generation_readiness.py`'s own docstring for the same
guarantee at the response-shape layer."""

from __future__ import annotations

from numeria_forge.generation.config import load_generation_config
from numeria_forge.generation.defaults import default_registry
from numeria_forge.generation.provider import KNOWN_DOMAINS
from numeria_forge.generation.readiness import ProviderReadiness, provider_readiness_report

from app.core import repository_root
from app.models.generation_readiness import (
    GenerationDiagnosticModel,
    ProviderReadinessCapabilitiesModel,
    ProviderReadinessModel,
    ProviderReadinessReportResponse,
)


class UnknownGenerationDomainError(ValueError):
    """Raised for a `domain` path parameter that isn't one of
    `numeria_forge.generation.provider.KNOWN_DOMAINS` -- the router
    catches this and returns 404, the same "domain must be a real,
    known domain" contract `generation_providers_service.py`'s own
    domain loop already assumes implicitly."""


def _readiness_model(readiness: ProviderReadiness) -> ProviderReadinessModel:
    capabilities = readiness.capabilities

    return ProviderReadinessModel(
        provider_id=readiness.provider_id,
        display_name=readiness.display_name,
        registered=readiness.registered,
        enabled=readiness.enabled,
        credentials_available=readiness.credentials_available,
        configuration_valid=readiness.configuration_valid,
        ready=readiness.ready,
        default=readiness.default,
        provider_kind=readiness.provider_kind,
        capabilities=ProviderReadinessCapabilitiesModel(
            supports_artwork=capabilities.artwork,
            supports_reference_images=capabilities.supports_reference_images,
            # v1.6.3 -- "deterministic, byte-reproducible output" maps
            # onto `is_placeholder`: see `ProviderReadinessCapabilitiesModel`'s
            # own docstring for why this Foundation's real provider
            # (OpenAI) never sets this, honestly, while the placeholder
            # always does.
            supports_deterministic_output=capabilities.is_placeholder,
        ),
        diagnostics=[
            GenerationDiagnosticModel(
                code=diagnostic.code,
                severity=diagnostic.severity.value,
                message=diagnostic.message,
                provider_id=diagnostic.provider_id,
            )
            for diagnostic in readiness.diagnostics
        ],
    )


def get_provider_readiness(domain: str) -> ProviderReadinessReportResponse:
    if domain not in KNOWN_DOMAINS:
        raise UnknownGenerationDomainError(
            f"'{domain}' is not a known generation domain "
            f"(known domains: {', '.join(KNOWN_DOMAINS)})."
        )

    registry = default_registry()
    config = load_generation_config(repository_root())

    report = provider_readiness_report(registry, domain, config=config)

    return ProviderReadinessReportResponse(
        default_provider_id=report.default_provider_id,
        providers=[_readiness_model(readiness) for readiness in report.providers],
    )
