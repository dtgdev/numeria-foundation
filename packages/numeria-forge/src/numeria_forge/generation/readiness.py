"""v1.6.3 -- "Real Provider Readiness". A provider-neutral answer to
one question every Studio surface eventually needs to ask before it
tries to generate anything real: *is this provider actually usable
right now, and if not, why not?*

Before this release, "registered" and "ready" were the same fact for
every provider in this Foundation: `OpenAIArtworkProvider` was only
ever constructed (and therefore only ever registered in
`default_registry()`) when `OPENAI_API_KEY` was already set (see
`generation/defaults.py`'s prior guard) -- so an unconfigured
Foundation simply never saw it at all, anywhere, with no diagnostic
explaining why. That collapsed two genuinely different questions
("does this Foundation know about this provider?" and "can this
provider generate right now?") into one boolean, which is exactly
backwards for a Studio trying to show a producer *why* a provider
isn't available yet -- "not registered" and "registered, but missing
credentials" call for completely different next actions (install a
plugin vs. set an environment variable).

This module defines the shared shape every provider now reports
itself through (`GenerationProvider.readiness()`, a concrete method on
the base class -- see `provider.py` -- so no existing external
`GenerationProvider` implementation is broken by this addition; it
simply inherits an "always ready" default unless it overrides the
method, exactly as `PlaceholderArtworkProvider`/`PlaceholderVoiceProvider`
now do implicitly), plus the one aggregating function
(`provider_readiness_report()`) that turns "every registered
provider's own self-report" into "which one should Generate actually
use, and what should the Studio tell a producer about every other
one." See `docs/architecture/REAL_PROVIDER_READINESS.md` for the full
design and the selection-precedence table this module implements.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from numeria_forge.diagnostics import Severity

if TYPE_CHECKING:
    from numeria_forge.generation.config import GenerationConfig
    from numeria_forge.generation.provider import ProviderCapabilities
    from numeria_forge.generation.registry import GenerationProviderRegistry

#: Stable diagnostic codes for provider-readiness findings -- checkable
#: by tests/callers without string-matching `message`, the same
#: `"generation.*"` convention `generation/errors.py`'s raised-exception
#: codes already follow. These are never raised as exceptions
#: themselves (that stays `errors.py`'s job, for a *caller*
#: precondition failure); they only ever appear inside a
#: `ProviderReadiness.diagnostics` tuple, describing why one provider
#: is or isn't ready.
CODE_PROVIDER_NOT_REGISTERED = "generation.provider-not-registered"
CODE_PROVIDER_DISABLED = "generation.provider-disabled"
CODE_CREDENTIALS_MISSING = "generation.credentials-missing"
CODE_CONFIGURATION_INVALID = "generation.configuration-invalid"
CODE_MODEL_MISSING = "generation.model-missing"
CODE_OUTPUT_FORMAT_UNSUPPORTED = "generation.output-format-unsupported"
CODE_OUTPUT_SIZE_INVALID = "generation.output-size-invalid"
CODE_PROVIDER_NOT_READY = "generation.provider-not-ready"

READINESS_DIAGNOSTIC_CODES = (
    CODE_PROVIDER_NOT_REGISTERED,
    CODE_PROVIDER_DISABLED,
    CODE_CREDENTIALS_MISSING,
    CODE_CONFIGURATION_INVALID,
    CODE_MODEL_MISSING,
    CODE_OUTPUT_FORMAT_UNSUPPORTED,
    CODE_OUTPUT_SIZE_INVALID,
    CODE_PROVIDER_NOT_READY,
)


@dataclass(frozen=True, slots=True)
class GenerationDiagnostic:
    """One structured readiness finding: what, how severe, about which
    provider. Deliberately narrower than the shared `numeria_forge.
    diagnostics.Diagnostic` (which carries a `location: Path` -- there
    is no file location for "OPENAI_API_KEY is not set") rather than
    stretching that type to fit; reuses its `Severity` vocabulary
    (`INFO`/`WARNING`/`ERROR`) for consistency instead of inventing a
    second one."""

    code: str
    severity: Severity
    message: str
    provider_id: str


@dataclass(frozen=True)
class ProviderReadiness:
    """One provider's own, self-reported readiness -- returned by
    `GenerationProvider.readiness()`, and (with `default` filled in)
    by `provider_readiness_report()` below. `ready` is the single
    boolean every gating decision (Generate button state, server-side
    generation guard) should actually read; every other boolean field
    exists so a diagnostic UI can explain *which* precondition failed,
    not just that one did.

        ready == registered and enabled and credentials_available and configuration_valid

    A provider must never report `ready=True` merely because its class
    exists and is importable -- registration on its own proves nothing
    about whether it can actually generate right now."""

    provider_id: str
    display_name: str
    registered: bool
    enabled: bool
    credentials_available: bool
    configuration_valid: bool
    ready: bool
    default: bool
    #: `"real"` for a genuine network-backed adapter, `"placeholder"`
    #: for a local, offline, always-available stand-in -- the same
    #: distinction `ProviderCapabilities.is_placeholder` already draws
    #: (v1.6.2), surfaced here as a plain string because it's exactly
    #: what a Studio badge (`REAL PROVIDER` / `OFFLINE PLACEHOLDER`)
    #: needs to render, without importing `ProviderCapabilities` just
    #: to read one flag.
    provider_kind: str
    capabilities: "ProviderCapabilities"
    diagnostics: tuple[GenerationDiagnostic, ...] = ()


@dataclass(frozen=True)
class ProviderReadinessReport:
    """Every artwork-capable (or voice-capable, or ...) provider's own
    `ProviderReadiness`, plus which one -- if any -- Generate should
    actually use. `default_provider_id` can name a provider whose own
    `ready` is `False`: an explicit `numeria.yaml` preference for a
    provider that turns out to be unconfigured is still reported as
    "the configured default" (with its own diagnostics explaining why
    it isn't ready) rather than silently substituted for something
    else -- see this module's own docstring and
    `provider_readiness_report()`'s precedence rules below."""

    default_provider_id: str | None
    providers: tuple[ProviderReadiness, ...]

    def get(self, provider_id: str) -> ProviderReadiness | None:
        return next((p for p in self.providers if p.provider_id == provider_id), None)


def provider_readiness_report(
    registry: "GenerationProviderRegistry",
    domain: str,
    *,
    config: "GenerationConfig | None" = None,
) -> ProviderReadinessReport:
    """The one function every readiness-aware selection surface in
    this Foundation should call -- the new `/api/generation/providers/
    {domain}` Studio endpoint, the enhanced `/api/generation-providers`
    page, and `artwork_authoring_service`'s own provider list/gate.
    Implements the precedence `docs/architecture/
    REAL_PROVIDER_READINESS.md` documents:

        1. An explicit `numeria.yaml` preference for this domain, if
           one is configured -- authoritative even if that provider
           turns out not to be ready (reported, never silently
           swapped for something else).
        2. Otherwise, the first registered, *ready*, non-placeholder
           provider.
        3. Otherwise, the first registered, *ready* provider at all
           (which may be the placeholder).
        4. Otherwise, no default at all (`default_provider_id=None`)
           -- every registered candidate for this domain exists but
           none of them can currently generate.

    A `numeria.yaml` preference naming a provider id that isn't
    registered *at all* (a typo, or a provider that was removed) still
    gets a synthesized `ProviderReadiness` entry
    (`registered=False`, `ready=False`, a `generation.
    provider-not-registered` diagnostic) appended to the report, rather
    than silently vanishing from it -- a producer looking at this
    report should never have to guess why their configured provider
    isn't in the list."""

    candidates = registry.by_capability(domain)
    readiness_by_id: dict[str, ProviderReadiness] = {
        candidate.provider_id: candidate.readiness(config=config)
        for candidate in candidates
    }

    configured_id = config.preferred_provider(domain) if config is not None else None

    if configured_id is not None and configured_id not in readiness_by_id:
        readiness_by_id[configured_id] = ProviderReadiness(
            provider_id=configured_id,
            display_name=configured_id,
            registered=False,
            enabled=False,
            credentials_available=False,
            configuration_valid=False,
            ready=False,
            default=False,
            provider_kind="unknown",
            capabilities=_empty_capabilities(),
            diagnostics=(
                GenerationDiagnostic(
                    code=CODE_PROVIDER_NOT_REGISTERED,
                    severity=Severity.ERROR,
                    message=(
                        f"numeria.yaml configures '{configured_id}' as the "
                        f"default provider for domain '{domain}', but no "
                        "registered provider with that id exists."
                    ),
                    provider_id=configured_id,
                ),
            ),
        )

    default_id: str | None
    if configured_id is not None:
        default_id = configured_id
    else:
        ready_real = next(
            (
                r.provider_id
                for r in readiness_by_id.values()
                if r.ready and r.provider_kind != "placeholder"
            ),
            None,
        )
        if ready_real is not None:
            default_id = ready_real
        else:
            default_id = next(
                (r.provider_id for r in readiness_by_id.values() if r.ready),
                None,
            )

    final = tuple(
        dataclasses.replace(readiness, default=(readiness.provider_id == default_id))
        for readiness in readiness_by_id.values()
    )

    return ProviderReadinessReport(default_provider_id=default_id, providers=final)


def _empty_capabilities() -> "ProviderCapabilities":
    from numeria_forge.generation.provider import ProviderCapabilities

    return ProviderCapabilities()
