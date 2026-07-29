"""Response models for `/api/generation/providers/{domain}` (v1.6.3 --
"Real Provider Readiness"). Mirrors `numeria_forge.generation.readiness`'s
own shape field-for-field -- `GenerationDiagnosticModel` /
`ProviderReadinessModel` / `ProviderReadinessReportResponse` are the
Pydantic view of `GenerationDiagnostic` / `ProviderReadiness` /
`ProviderReadinessReport`, nothing more. Deliberately its own module
(not folded into `generation_providers.py`, the pre-existing v0.96.0
read-only dashboard's models) so the new endpoint's response shape can
match the spec's own JSON example exactly, while `generation_providers.py`
imports `GenerationDiagnosticModel` from here to extend its own
`RegisteredProviderModel` with the same readiness fields, rather than
defining the diagnostic shape twice.

Security note (spec's own "Security Requirements", honored here by
construction): every field on `ProviderReadinessModel` is a boolean,
an enum-like string, or a diagnostic *message* -- there is no field
anywhere in this shape capable of carrying a credential value.
`credentials_available` is exactly what `ProviderReadiness` itself
carries -- a boolean, never the key. See `numeria_forge.generation.
readiness.ProviderReadiness`'s own docstring for the same guarantee at
the domain-model layer this Pydantic shape only ever mirrors."""

from __future__ import annotations

from pydantic import BaseModel, Field


class GenerationDiagnosticModel(BaseModel):
    """One structured readiness finding -- mirrors
    `numeria_forge.generation.readiness.GenerationDiagnostic` exactly.
    `code` is always one of the 8 stable `generation.*` diagnostic
    codes (see `numeria_forge.generation.readiness.
    READINESS_DIAGNOSTIC_CODES`) -- checkable by the frontend without
    string-matching `message`."""

    code: str
    severity: str
    message: str
    provider_id: str


class ProviderReadinessCapabilitiesModel(BaseModel):
    """The narrow capability slice the spec's own JSON example asks
    for on this endpoint -- `supports_artwork` (this domain-scoped
    endpoint's own relevance check), `supports_reference_images`
    (v1.5.0's own capability flag), and `supports_deterministic_output`
    (mapped from `ProviderCapabilities.is_placeholder` -- see
    `numeria_forge.generation.provider.ProviderCapabilities.
    is_placeholder`'s own docstring: "deterministic, byte-reproducible
    output" is precisely and only true of the placeholder provider
    today). The full `ProviderCapabilitiesModel` (every domain flag,
    seed/negative-prompt/transparency support, resolution/duration
    ceilings) still lives in `generation_providers.py`'s own dashboard
    response -- this is a deliberately smaller, domain-scoped view."""

    supports_artwork: bool
    supports_reference_images: bool
    supports_deterministic_output: bool


class ProviderReadinessModel(BaseModel):
    """One provider's own readiness -- mirrors `ProviderReadiness`
    field-for-field. `ready` is the single boolean the Studio's own
    provider selector and Generate-button gating should read; every
    other boolean exists so the Studio can explain *which*
    precondition failed."""

    provider_id: str
    display_name: str
    registered: bool
    enabled: bool
    credentials_available: bool
    configuration_valid: bool
    ready: bool
    default: bool
    provider_kind: str
    capabilities: ProviderReadinessCapabilitiesModel
    diagnostics: list[GenerationDiagnosticModel] = Field(default_factory=list)


class ProviderReadinessReportResponse(BaseModel):
    """The full response body for `GET /api/generation/providers/{domain}`
    -- mirrors `ProviderReadinessReport` exactly, per the spec's own
    example (`default_provider_id` + `providers: [...]`)."""

    default_provider_id: str | None
    providers: list[ProviderReadinessModel]
