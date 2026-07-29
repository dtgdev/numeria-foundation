"""`default_registry()` -- the one `GenerationProviderRegistry` every
real call site (production handlers, `forge generation` CLI, the
Studio backend) actually uses, pre-populated with this release's
placeholder providers plus (v0.97.0) `OpenAIArtworkProvider`, but only
when it can actually be constructed. Kept as its own module (not
inside `registry.py`, which stays generic and provider-agnostic) so
that registering a real provider is a change to this one function, not
to `GenerationProviderRegistry` itself."""

from __future__ import annotations

from numeria_forge.generation.providers.openai_artwork import OpenAIArtworkProvider
from numeria_forge.generation.providers.placeholder_artwork import PlaceholderArtworkProvider
from numeria_forge.generation.providers.placeholder_voice import PlaceholderVoiceProvider
from numeria_forge.generation.registry import GenerationProviderRegistry

_registry: GenerationProviderRegistry | None = None


def build_default_registry() -> GenerationProviderRegistry:
    """A fresh registry with every placeholder provider registered,
    used directly by tests (each gets its own isolated registry) and
    by `default_registry()` below (built once, reused).

    v1.6.3 -- "Real Provider Readiness" changed how `OpenAIArtworkProvider`
    is registered here. Before this release it was registered only when
    `OPENAI_API_KEY` was already set (its constructor raised otherwise) --
    so a Foundation with no key simply never saw it at all, anywhere,
    with no diagnostic explaining why not. `OpenAIArtworkProvider()`'s
    constructor no longer raises for a missing key (see its own updated
    docstring), so it is now registered here *unconditionally* -- offline
    safety (per spec: "tests, compilation, and local development must
    continue working with no network and no credentials") is preserved
    not by omitting the provider, but by it honestly reporting
    `readiness().ready == False` (with a `generation.credentials-missing`
    diagnostic) whenever no key is present, and by `generate()`'s own
    early guard refusing to attempt a network call without one. Every
    existing caller that resolves a provider via `GenerationProviderRegistry.
    get_default()` (rather than an explicit `provider_id`) is unaffected:
    `get_default()` is itself readiness-aware as of this release (see
    `registry.py`), so it still prefers the ready placeholder over an
    unready OpenAI provider in exactly this sandbox's own real,
    keyless state."""

    registry = GenerationProviderRegistry()
    registry.register(PlaceholderArtworkProvider())
    registry.register(PlaceholderVoiceProvider())
    registry.register(OpenAIArtworkProvider())

    return registry


def default_registry() -> GenerationProviderRegistry:
    """The process-wide default registry, built lazily on first use
    and cached -- every real call site (handlers, CLI, Studio backend)
    shares this one instance, so a provider registered/unregistered
    through one surface (e.g. a future `forge generation provider
    register`) is visible to every other surface in the same process,
    the same "one shared registry" shape a real deployment needs."""

    global _registry
    if _registry is None:
        _registry = build_default_registry()
    return _registry
