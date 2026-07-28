"""Backend for the read-only Generation Providers Studio page (v0.96.0
-- "Creative Generation Provider Framework"). Thin: reads
`numeria_forge.generation.defaults.default_registry()` and
`numeria_forge.generation.config.load_generation_config()`, exactly
what `forge generation providers`/`forge generation provider show`
already read -- this module adds no new logic of its own, only the
Pydantic response shape the Studio frontend needs."""

from __future__ import annotations

from numeria_forge.generation.config import load_generation_config
from numeria_forge.generation.defaults import default_registry
from numeria_forge.generation.errors import ProviderNotFoundError
from numeria_forge.generation.provider import KNOWN_DOMAINS

from app.core import repository_root
from app.models.generation_providers import (
    DomainProviderStatus,
    GenerationProvidersResponse,
    ProviderCapabilitiesModel,
    RegisteredProviderModel,
)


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
        max_resolution=list(capabilities.max_resolution) if capabilities.max_resolution else None,
        max_duration_seconds=capabilities.max_duration_seconds,
    )


def get_generation_providers() -> GenerationProvidersResponse:
    registry = default_registry()
    config = load_generation_config(repository_root())

    domains: list[DomainProviderStatus] = []
    for domain in KNOWN_DOMAINS:
        try:
            provider = registry.get_default(domain, config=config)
        except ProviderNotFoundError:
            # v0.98.1: distinguish "has a numeria.yaml preference but it
            # isn't currently resolvable" from "never configured at all",
            # rather than collapsing both into `configured=False`.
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

        domains.append(
            DomainProviderStatus(
                domain=domain,
                provider_id=provider.provider_id,
                provider_version=provider.provider_version,
                configured=config.preferred_provider(domain) is not None,
                status="Ready",
            )
        )

    registered_providers = [
        RegisteredProviderModel(
            provider_id=provider.provider_id,
            provider_version=provider.provider_version,
            capabilities=_capabilities_model(provider.capabilities),
        )
        for provider in registry.list_providers()
    ]

    return GenerationProvidersResponse(domains=domains, registered_providers=registered_providers)
