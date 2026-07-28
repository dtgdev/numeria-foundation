"""`default_registry()` -- the one `GenerationProviderRegistry` every
real call site (production handlers, `forge generation` CLI, the
Studio backend) actually uses, pre-populated with this release's
placeholder providers plus (v0.97.0) `OpenAIArtworkProvider`, but only
when it can actually be constructed. Kept as its own module (not
inside `registry.py`, which stays generic and provider-agnostic) so
that registering a real provider is a change to this one function, not
to `GenerationProviderRegistry` itself."""

from __future__ import annotations

import os

from numeria_forge.generation.providers.openai_artwork import (
    OpenAIArtworkProvider,
    OpenAIArtworkProviderError,
)
from numeria_forge.generation.providers.placeholder_artwork import PlaceholderArtworkProvider
from numeria_forge.generation.providers.placeholder_voice import PlaceholderVoiceProvider
from numeria_forge.generation.registry import GenerationProviderRegistry

_registry: GenerationProviderRegistry | None = None


def build_default_registry() -> GenerationProviderRegistry:
    """A fresh registry with every placeholder provider registered,
    used directly by tests (each gets its own isolated registry) and
    by `default_registry()` below (built once, reused).

    `OpenAIArtworkProvider` (v0.97.0) is registered only when
    `OPENAI_API_KEY` is actually set in the environment -- offline
    safety, per spec: "the placeholder provider remains the default
    unless explicitly changed; tests, compilation, and local
    development must continue working with no network and no
    credentials." Without a key, `OpenAIArtworkProvider()`'s own
    constructor raises `OpenAIArtworkProviderError` immediately (the
    same fail-fast-at-construction shape `OpenAITTSProvider` already
    established for voice) -- this function catches exactly that one
    error and simply doesn't register the provider, rather than
    letting it propagate and take down every other caller of this
    registry (the CLI, every Production handler, the Studio backend)
    just because no OpenAI credentials happen to be configured."""

    registry = GenerationProviderRegistry()
    registry.register(PlaceholderArtworkProvider())
    registry.register(PlaceholderVoiceProvider())

    if os.environ.get("OPENAI_API_KEY"):
        try:
            registry.register(OpenAIArtworkProvider())
        except OpenAIArtworkProviderError:
            pass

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
