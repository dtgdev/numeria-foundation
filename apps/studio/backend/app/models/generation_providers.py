"""Response models for `/api/generation-providers` (v0.96.0 --
"Creative Generation Provider Framework"). Read-only: this Studio page
displays what's registered/configured, it doesn't let a producer
change it yet (per spec, "No provider editing yet").

v1.6.3 -- "Real Provider Readiness" turns this into the spec's own
"operational provider dashboard" (section 9): `RegisteredProviderModel`
gains display name / provider kind / registration+readiness booleans /
model+output configuration / credential availability / diagnostics,
sourced the same way `/api/generation/providers/{domain}` is (via
`numeria_forge.generation.readiness.provider_readiness_report()`), so
this page and that endpoint can never disagree about whether a
provider is actually ready. `GenerationDiagnosticModel` is imported
from `generation_readiness.py` rather than redefined here -- one
Pydantic shape for one domain concept, reused by both response
bodies."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.generation_readiness import GenerationDiagnosticModel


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
    #: v1.5.0's own capability flag -- added here in v1.6.3 alongside
    #: `is_placeholder` below; both existed on the domain-model
    #: `ProviderCapabilities` dataclass well before this release but
    #: were never surfaced on this particular Pydantic view until now.
    supports_reference_images: bool = False
    #: v1.6.2's own capability flag, surfaced here in v1.6.3 so this
    #: dashboard can label a provider "Real" vs. "Offline Placeholder"
    #: the same way the new readiness endpoint's `provider_kind` does.
    is_placeholder: bool = False
    max_resolution: list[int] | None
    max_duration_seconds: float | None


class ProviderOutputConfigModel(BaseModel):
    """v1.6.3. Whatever `numeria.yaml`'s own `generation.<domain>.
    providers.<provider_id>:` block configures for this provider --
    `model`/`size`/`quality`/`output_format`, each `None` when unset.
    Never includes a credential value: this is exactly the same
    `settings_for()` slice `OpenAIArtworkProvider.readiness()` itself
    reads, and that method never puts a secret into its own settings
    dict (`numeria.yaml` itself only ever records provider *selection
    and configuration* -- see `generation/config.py`'s own
    docstring)."""

    model: str | None = None
    size: str | None = None
    quality: str | None = None
    output_format: str | None = None


class RegisteredProviderModel(BaseModel):
    provider_id: str
    provider_version: str
    capabilities: ProviderCapabilitiesModel

    # -- v1.6.3 "operational provider dashboard" fields, one section 9
    # bullet each: display name, provider type, registration status,
    # readiness, default status, model/output configuration,
    # credentials available/unavailable, diagnostics. `default` is
    # `True` iff this provider is the resolved default for *any* domain
    # it supports (a provider capable of more than one domain could in
    # principle be default for one and not another; this dashboard
    # lists providers once, not once per domain, so it reports
    # "default for at least one of its own domains" rather than
    # duplicating rows).
    display_name: str = ""
    provider_kind: str = "real"
    registered: bool = True
    enabled: bool = True
    credentials_available: bool = True
    configuration_valid: bool = True
    ready: bool = True
    default: bool = False
    output_config: ProviderOutputConfigModel = Field(
        default_factory=ProviderOutputConfigModel
    )
    diagnostics: list[GenerationDiagnosticModel] = Field(default_factory=list)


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
