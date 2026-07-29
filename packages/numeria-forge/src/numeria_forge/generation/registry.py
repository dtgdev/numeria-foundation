"""`GenerationProviderRegistry` -- register/unregister/look-up-by-id/
look-up-by-capability/list-installed/determine-default, exactly the
six responsibilities the spec names. A plain in-memory registry (no
persistence of its own -- what's *registered* is a runtime fact about
this process, e.g. "the OpenAI adapter is only registered when
`OPENAI_API_KEY` is set"; what's *preferred* per domain is the
persisted fact, read from `numeria.yaml` via `config.py`)."""

from __future__ import annotations

from numeria_forge.generation.config import GenerationConfig
from numeria_forge.generation.errors import ProviderNotFoundError
from numeria_forge.generation.provider import GenerationProvider


class GenerationProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, GenerationProvider] = {}
        #: Registration order, oldest first -- `get_default()`'s own
        #: fallback ("first registered provider supporting this
        #: domain") reads this, not dict iteration order, so it stays
        #: correct even if a future Python/dict implementation detail
        #: changes (today's dicts are already insertion-ordered, but
        #: this makes the dependency explicit rather than incidental).
        self._registration_order: list[str] = []

    def register(self, provider: GenerationProvider) -> None:
        """Register `provider`, keyed by its own `provider_id`.
        Re-registering the same `provider_id` replaces the prior
        instance in place but keeps its original registration-order
        position -- a provider being reconfigured/reloaded shouldn't
        silently become the new implicit default just by being
        re-registered."""

        provider_id = provider.provider_id
        if provider_id not in self._providers:
            self._registration_order.append(provider_id)
        self._providers[provider_id] = provider

    def unregister(self, provider_id: str) -> None:
        """No-op if `provider_id` isn't registered -- unregistering
        something that was never there isn't an error, the same
        forgiving shape `dict.pop(key, None)` already has."""

        self._providers.pop(provider_id, None)
        if provider_id in self._registration_order:
            self._registration_order.remove(provider_id)

    def get(self, provider_id: str) -> GenerationProvider:
        """Raises `ProviderNotFoundError` -- not `KeyError` -- so
        every caller (CLI, handler, Studio backend) can catch one
        stable exception type regardless of which registry method
        failed to resolve a provider."""

        provider = self._providers.get(provider_id)
        if provider is None:
            raise ProviderNotFoundError(
                f"no registered provider with id '{provider_id}'"
            )
        return provider

    def list_providers(self) -> tuple[GenerationProvider, ...]:
        """Every registered provider, in registration order --
        `forge generation providers` and the Studio's Generation
        Providers page both list exactly this."""

        return tuple(self._providers[pid] for pid in self._registration_order)

    def by_capability(self, domain: str) -> tuple[GenerationProvider, ...]:
        """Every registered provider whose `capabilities` advertise
        `domain`, in registration order -- planning/handler code
        should call this (or `get_default()`) instead of ever
        filtering `list_providers()` by `provider_id`."""

        return tuple(
            provider
            for provider in self.list_providers()
            if provider.capabilities.supports_domain(domain)
        )

    def get_default(
        self, domain: str, *, config: GenerationConfig | None = None
    ) -> GenerationProvider:
        """The provider a caller should use for `domain` when it
        hasn't been given a specific `provider_id` -- what every
        handler (`artwork.generate`/`voice.generate`) and `forge
        generation provider <domain>` both resolve through. Resolution
        order: (1) `config`'s own preferred `provider_id` for this
        domain, if one is configured *and* that provider is actually
        registered and does support this domain (returned regardless
        of its own readiness -- an explicit preference is
        authoritative here, same as it always has been; a caller that
        needs to know *whether* that choice is actually usable right
        now should call `numeria_forge.generation.readiness.
        provider_readiness_report()` instead, not this method); (2)
        the first-registered, *ready*, non-placeholder provider that
        supports this domain, if one exists; (3) the first-registered
        provider that is merely *ready* (which may be the placeholder);
        (4) the first-registered provider that supports this domain at
        all, ready or not (so this method still always returns
        *something* for backward compatibility -- see below); (5)
        `ProviderNotFoundError` if nothing registered supports this
        domain at all.

        v1.6.3 -- "Real Provider Readiness" changed what step (2)/(3)
        actually check: before this release, every registered provider
        was axiomatically usable (a real provider like
        `OpenAIArtworkProvider` simply never registered itself at all
        when unconfigured -- see `generation/defaults.py`'s prior
        guard), so "registered" and "ready" were the same fact and
        `is_placeholder` alone was enough to prefer a real provider.
        Now that a real provider registers itself unconditionally and
        reports its own readiness instead (so the Studio can show
        *why* it isn't ready, rather than not showing it at all), this
        method must check `.readiness(config=config).ready` too --
        otherwise, in a Foundation with no `OPENAI_API_KEY` (this
        sandbox's own real state), this method would start preferring
        an unusable `OpenAIArtworkProvider` over the perfectly usable
        placeholder, breaking every existing caller that relies on
        `get_default()` never handing back something that can't
        actually generate. Step (4) preserves that same "never raise
        just because nothing's ready" guarantee for the rare case
        where literally nothing registered for this domain is ready at
        all (falls back to the old, pre-v1.6.3 "first registered"
        behavior) -- callers that need to *know* readiness before
        generating should read `ProviderReadiness.ready` themselves via
        `provider_readiness_report()`, not infer it from what this
        method quietly returns."""

        candidates = self.by_capability(domain)
        if not candidates:
            raise ProviderNotFoundError(
                f"no registered provider supports domain '{domain}'"
            )

        if config is not None:
            preferred_id = config.preferred_provider(domain)
            if preferred_id is not None:
                for candidate in candidates:
                    if candidate.provider_id == preferred_id:
                        return candidate
                raise ProviderNotFoundError(
                    f"numeria.yaml configures '{preferred_id}' as the "
                    f"provider for domain '{domain}', but no registered "
                    f"provider with that id supports '{domain}'"
                )

        readiness_by_id = {
            candidate.provider_id: candidate.readiness(config=config)
            for candidate in candidates
        }

        for candidate in candidates:
            readiness = readiness_by_id[candidate.provider_id]
            if readiness.ready and not candidate.capabilities.is_placeholder:
                return candidate

        for candidate in candidates:
            if readiness_by_id[candidate.provider_id].ready:
                return candidate

        return candidates[0]
