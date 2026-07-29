"""Backend for the Generation Providers Studio page (v0.96.0 --
"Creative Generation Provider Framework"; extended in v1.6.3 -- "Real
Provider Readiness" into an operational dashboard). Thin: reads
`numeria_forge.generation.defaults.default_registry()` and
`numeria_forge.generation.config.load_generation_config()`, exactly
what `forge generation providers`/`forge generation provider show`
already read -- and, as of v1.6.3, also calls
`numeria_forge.generation.readiness.provider_readiness_report()` per
domain, the same function `/api/generation/providers/{domain}` itself
calls, so this page and that endpoint can never disagree about whether
a provider is ready."""

from __future__ import annotations

from numeria_forge.generation.config import GenerationConfig, load_generation_config
from numeria_forge.generation.defaults import default_registry
from numeria_forge.generation.errors import ProviderNotFoundError
from numeria_forge.generation.provider import KNOWN_DOMAINS
from numeria_forge.generation.readiness import ProviderReadiness, provider_readiness_report
from numeria_forge.generation.registry import GenerationProviderRegistry

from app.core import repository_root
from app.models.generation_providers import (
    DomainProviderStatus,
    GenerationProvidersResponse,
    ProviderCapabilitiesModel,
    ProviderOutputConfigModel,
    RegisteredProviderModel,
)
from app.models.generation_readiness import GenerationDiagnosticModel


def _capabilities_model(capabilities) -> ProviderCapabilitiesModel:
    return ProviderCapabilitiesModel(
        artwork=capabilities.artwork,
        voice=capabilities.voice,
        animation=capabilities.animation,
        video=capabilities.video,
        music=capabilities.music,
        book_rendering=capabilities.book_rendering,
        supports_seed=capabilities.supports_seed,
        supports_negative_prompt=capabilities.supports_negative_prompt,
        supports_transparency=capabilities.supports_transparency,
        supports_reference_images=capabilities.supports_reference_images,
        is_placeholder=capabilities.is_placeholder,
        max_resolution=list(capabilities.max_resolution) if capabilities.max_resolution else None,
        max_duration_seconds=capabilities.max_duration_seconds,
    )


def _primary_domain(provider) -> str | None:
    """The first domain (in `KNOWN_DOMAINS` order) this provider
    supports -- used only to pick which of `numeria.yaml`'s
    `generation.<domain>.providers.<id>:` settings blocks to show as
    this provider's own "output configuration" on the dashboard. A
    provider supporting more than one domain (none do yet in this
    Foundation) would only ever show its first domain's settings here
    -- a deliberate, documented simplification, not a bug: extending
    this to render one settings block per supported domain is
    straightforward but unneeded until a real multi-domain provider
    exists."""

    for domain in KNOWN_DOMAINS:
        if provider.capabilities.supports_domain(domain):
            return domain
    return None


def _output_config_model(
    config: GenerationConfig, domain: str | None, provider_id: str
) -> ProviderOutputConfigModel:
    if domain is None:
        return ProviderOutputConfigModel()

    settings = config.settings_for(domain, provider_id)
    return ProviderOutputConfigModel(
        model=str(settings["model"]) if "model" in settings else None,
        size=str(settings["size"]) if "size" in settings else None,
        quality=str(settings["quality"]) if "quality" in settings else None,
        output_format=str(settings["output_format"]) if "output_format" in settings else None,
    )


def _readiness_for_provider(
    registry: GenerationProviderRegistry,
    config: GenerationConfig,
    provider,
    default_provider_ids: set[str],
) -> ProviderReadiness:
    """This provider's own readiness, computed directly via
    `provider.readiness(config=config)` (not by re-deriving it from a
    per-domain `provider_readiness_report()` call) -- correct because
    `readiness()` is already provider-scoped, not domain-scoped (see
    `GenerationProvider.readiness()`'s own docstring); `default` is
    overlaid separately from `default_provider_ids`, which *is*
    accumulated across every domain's own `provider_readiness_report()`
    call in `get_generation_providers()` below."""

    readiness = provider.readiness(config=config)
    if readiness.provider_id in default_provider_ids and not readiness.default:
        import dataclasses

        readiness = dataclasses.replace(readiness, default=True)
    return readiness


def get_generation_providers() -> GenerationProvidersResponse:
    registry = default_registry()
    config = load_generation_config(repository_root())

    domains: list[DomainProviderStatus] = []
    default_provider_ids: set[str] = set()

    for domain in KNOWN_DOMAINS:
        report = provider_readiness_report(registry, domain, config=config)
        if report.default_provider_id:
            default_provider_ids.add(report.default_provider_id)

        if report.default_provider_id is None:
            preferred = config.preferred_provider(domain)
            domains.append(
                DomainProviderStatus(
                    domain=domain,
                    provider_id=preferred,
                    provider_version=None,
                    configured=preferred is not None,
                    status="Configured" if preferred is not None else "Unavailable",
                )
            )
            continue

        default_entry = report.get(report.default_provider_id)
        try:
            provider = registry.get(report.default_provider_id)
            provider_version = provider.provider_version
        except ProviderNotFoundError:
            provider_version = None

        domains.append(
            DomainProviderStatus(
                domain=domain,
                provider_id=report.default_provider_id,
                provider_version=provider_version,
                configured=config.preferred_provider(domain) is not None,
                status="Ready" if (default_entry and default_entry.ready) else "Not Ready",
            )
        )

    registered_providers: list[RegisteredProviderModel] = []
    for provider in registry.list_providers():
        readiness = _readiness_for_provider(registry, config, provider, default_provider_ids)
        domain = _primary_domain(provider)

        registered_providers.append(
            RegisteredProviderModel(
                provider_id=provider.provider_id,
                provider_version=provider.provider_version,
                capabilities=_capabilities_model(provider.capabilities),
                display_name=readiness.display_name,
                provider_kind=readiness.provider_kind,
                registered=readiness.registered,
                enabled=readiness.enabled,
                credentials_available=readiness.credentials_available,
                configuration_valid=readiness.configuration_valid,
                ready=readiness.ready,
                default=readiness.default,
                output_config=_output_config_model(config, domain, provider.provider_id),
                diagnostics=[
                    GenerationDiagnosticModel(
                        code=d.code,
                        severity=d.severity.value,
                        message=d.message,
                        provider_id=d.provider_id,
                    )
                    for d in readiness.diagnostics
                ],
            )
        )

    return GenerationProvidersResponse(domains=domains, registered_providers=registered_providers)
