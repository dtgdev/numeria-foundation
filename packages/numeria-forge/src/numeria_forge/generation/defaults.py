"""`default_registry()` -- the one `GenerationProviderRegistry` every
real call site (production handlers, `forge generation` CLI, the
Studio backend) actually uses, pre-populated with this release's two
placeholder providers. Kept as its own module (not inside
`registry.py`, which stays generic and provider-agnostic) so that
registering a real provider later -- e.g. an OpenAI artwork adapter,
per the roadmap's own v0.94-0.97 follow-ons -- is a change to this one
function, not to `GenerationProviderRegistry` itself."""

from __future__ import annotations

from numeria_forge.generation.providers.placeholder_artwork import PlaceholderArtworkProvider
from numeria_forge.generation.providers.placeholder_voice import PlaceholderVoiceProvider
from numeria_forge.generation.registry import GenerationProviderRegistry

_registry: GenerationProviderRegistry | None = None


def build_default_registry() -> GenerationProviderRegistry:
    """A fresh registry with both placeholder providers registered --
    used directly by tests (each gets its own isolated registry) and
    by `default_registry()` below (built once, reused)."""

    registry = GenerationProviderRegistry()
    registry.register(PlaceholderArtworkProvider())
    registry.register(PlaceholderVoiceProvider())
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
