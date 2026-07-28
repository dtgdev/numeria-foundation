"""Response models for `/api/generation-providers` (v0.96.0 --
"Creative Generation Provider Framework"). Read-only: this Studio page
displays what's registered/configured, it doesn't let a producer
change it yet (per spec, "No provider editing yet")."""

from __future__ import annotations

from pydantic import BaseModel


class ProviderCapabilitiesModel(BaseModel):
    artwork: bool
    voice: bool
    animation: bool
    video: bool
    music: bool
    book_rendering: bool
    supports_seed: bool
    supports_negative_prompt: bool
    supports_transparency: bool
    max_resolution: list[int] | None
    max_duration_seconds: float | None


class RegisteredProviderModel(BaseModel):
    provider_id: str
    provider_version: str
    capabilities: ProviderCapabilitiesModel


class DomainProviderStatus(BaseModel):
    """One row of the spec's own mockup ("Artwork / Placeholder /
    Ready"): the domain, the provider currently resolved as its
    default (`None` if nothing registered supports this domain yet),
    whether that resolution came from an explicit `numeria.yaml`
    preference, and a human-readable `status`."""

    domain: str
    provider_id: str | None
    provider_version: str | None
    configured: bool
    status: str


class GenerationProvidersResponse(BaseModel):
    domains: list[DomainProviderStatus]
    registered_providers: list[RegisteredProviderModel]
