"""`GenerationProvider` -- the one interface every creative-generation
backend implements, whatever domain (artwork/voice/animation/video/
music/book_rendering) or engine (a local deterministic renderer, a
cloud diffusion/TTS/video API) it is. Mirrors the exact shape the
spec's own illustrative snippet gives, plus `provider_version` --
omitted from that snippet's `...` placeholders but required here for
parity with the existing `ArtworkProvider`/`VoiceProvider` interfaces
this framework wraps (both already record `provider_id`/
`provider_version` onto every take, see `numeria_forge.artwork.
providers.base`/`numeria_forge.voice.providers.base`), and because a
provider's own behavior can change (a new model version, a different
rendering algorithm) independent of this package's own version.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from numeria_forge.generation.config import GenerationConfig
    from numeria_forge.generation.readiness import ProviderReadiness
    from numeria_forge.generation.request import GenerationRequest
    from numeria_forge.generation.result import GenerationResult

#: Every domain this framework's shape must support, per spec ("The
#: framework must not assume images"). Only `artwork`/`voice` have a
#: registered provider in this release (v0.96.0's own acceptance
#: criteria only require those two to use the registry) -- `animation`/
#: `video`/`music`/`book_rendering` exist here so `ProviderCapabilities`/
#: `GenerationRequest.domain` are correct today rather than needing a
#: breaking shape change whenever a real provider for one of them
#: arrives (the roadmap's own v0.96-0.97 follow-ons).
DOMAIN_ARTWORK = "artwork"
DOMAIN_VOICE = "voice"
DOMAIN_ANIMATION = "animation"
DOMAIN_VIDEO = "video"
DOMAIN_MUSIC = "music"
DOMAIN_BOOK_RENDERING = "book_rendering"

KNOWN_DOMAINS = (
    DOMAIN_ARTWORK,
    DOMAIN_VOICE,
    DOMAIN_ANIMATION,
    DOMAIN_VIDEO,
    DOMAIN_MUSIC,
    DOMAIN_BOOK_RENDERING,
)


@dataclass(frozen=True)
class ProviderCapabilities:
    """What one provider can actually do -- planning/handler code
    queries these fields (`registry.by_capability("artwork")`,
    `capabilities.supports_seed`) instead of ever comparing a
    `provider_id` string against a hardcoded list, the spec's own
    "capabilities instead of hardcoded types" principle."""

    artwork: bool = False
    voice: bool = False
    animation: bool = False
    video: bool = False
    music: bool = False
    book_rendering: bool = False

    supports_seed: bool = False
    supports_negative_prompt: bool = False
    supports_transparency: bool = False
    #: v1.5.0 -- "Character Reference Set Foundation". `True` iff this
    #: provider actually reads `GenerationRequest.reference_assets`
    #: and uses them to guide generation (an image-to-image or
    #: reference-conditioned endpoint) -- queried the same way every
    #: other capability flag here is, never inferred from
    #: `provider_id`. `False` (the default) for every provider shipped
    #: before this release; a caller offering reference assets to a
    #: provider that doesn't advertise this should expect them to be
    #: silently ignored, the same "provider ignores what it doesn't
    #: recognize" contract `metadata` already has.
    supports_reference_images: bool = False

    #: (width_px, height_px) -- artwork/video only; `None` for a
    #: provider with no meaningful resolution ceiling (voice/music).
    max_resolution: tuple[int, int] | None = None
    #: Voice/video/music only; `None` for a provider with no
    #: meaningful duration ceiling (artwork).
    max_duration_seconds: float | None = None

    #: v1.6.2 -- "Artwork Generation Experience Polish". `True` for a
    #: local, offline, always-available stand-in (`Placeholder
    #: ArtworkProvider`/`PlaceholderVoiceProvider`) that exists so this
    #: Foundation works with no network and no credentials -- never for
    #: a real network-backed adapter, whatever domain or vendor.
    #: `GenerationProviderRegistry.get_default()` reads this (not a
    #: `provider_id` string check) to prefer a real provider over the
    #: offline stand-in when both are registered and neither is
    #: explicitly configured -- the same "capabilities instead of
    #: hardcoded types" principle every other flag on this dataclass
    #: already follows.
    is_placeholder: bool = False

    def supports_domain(self, domain: str) -> bool:
        """`True` iff this provider advertises support for `domain` --
        the one method `GenerationProviderRegistry.by_capability()`
        and `get_default()` actually call; every domain flag above is
        a plain `bool` attribute, looked up by name rather than
        requiring a domain -> attribute mapping maintained in two
        places."""

        return bool(getattr(self, domain, False))


class GenerationProvider(ABC):
    """One creative-generation backend, of any domain. `generate()`
    never raises for an ordinary generation failure (a timeout, a
    rejected prompt, an authentication error) -- it returns a
    `GenerationResult(success=False, diagnostics=(...))` instead, the
    same "describe the failure in the result, don't throw" shape
    `ValidationResult`/`HandlerResult` already use elsewhere in this
    codebase. It's expected to raise only a `GenerationError` subclass
    (see `numeria_forge.generation.errors`) for a precondition the
    *caller* got wrong -- an unsupported domain, a malformed request --
    since that's a programming error in the calling code, not
    something a draft take's own diagnostics should record."""

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """A short, stable, globally-unique identifier (e.g.
        `"placeholder-artwork"`) -- used as the `GenerationProviderRegistry`
        lookup key, the `generation.provider` config value, and the
        `--provider` CLI flag's value. Globally unique (not just
        unique per domain) because a single provider instance can
        advertise support for more than one domain."""

    @property
    @abstractmethod
    def provider_version(self) -> str:
        """This adapter's own version string, independent of
        `numeria_forge`'s package version -- a provider can change its
        generation behavior (a new model, a different rendering
        algorithm) without a new Forge release."""

    @property
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """What this provider can do -- queried by the registry
        (`by_capability`/`get_default`), the CLI
        (`forge generation provider capabilities`), and the Studio's
        read-only Generation Providers page. Never mutated after
        construction; a provider whose capabilities can genuinely
        change at runtime (e.g. discovered from a live API call)
        should recompute a fresh `ProviderCapabilities` each time this
        property is read, not cache one that can go stale."""

    def readiness(
        self, *, config: "GenerationConfig | None" = None
    ) -> "ProviderReadiness":
        """v1.6.3 -- "Real Provider Readiness". Whether this specific,
        already-constructed provider instance can actually generate
        right now -- not just whether its class exists and is
        registered. Deliberately a concrete method with a trivial
        "always ready" default, not an `@abstractmethod`: adding a new
        required method to this ABC would break every external
        `GenerationProvider` implementation built against the v1
        plugin API's compatibility lock (see `docs/architecture/
        PLUGIN_API.md`) the moment they upgrade, for a question their
        provider may not even need to answer (a simple local adapter
        with no credentials or configuration to check has nothing
        useful to add beyond "yes, I'm ready"). A provider that *does*
        have real preconditions -- credentials, a configured model, a
        supported output format -- should override this, exactly as
        `OpenAIArtworkProvider.readiness()` does; see
        `numeria_forge.generation.readiness` for the full
        `ProviderReadiness` shape and the `provider_readiness_report()`
        aggregator every Studio surface actually calls."""

        from numeria_forge.generation.readiness import ProviderReadiness

        return ProviderReadiness(
            provider_id=self.provider_id,
            # A basic, still-never-the-raw-id fallback ("placeholder-artwork"
            # -> "Placeholder Artwork") for any provider that doesn't
            # override this method with its own producer-facing name
            # (as `OpenAIArtworkProvider.readiness()` does with "OpenAI
            # GPT Image") -- every Studio surface that renders
            # `ProviderReadiness.display_name` (the Artwork Studio
            # provider card, the Generation Providers dashboard) should
            # never need to fall back to `provider_id` itself.
            display_name=self.provider_id.replace("-", " ").replace("_", " ").title(),
            registered=True,
            enabled=True,
            credentials_available=True,
            configuration_valid=True,
            ready=True,
            default=False,
            provider_kind="placeholder" if self.capabilities.is_placeholder else "real",
            capabilities=self.capabilities,
            diagnostics=(),
        )

    @abstractmethod
    def generate(self, request: "GenerationRequest") -> "GenerationResult":
        """Produce real output for `request`. Domain-neutral in and
        out: takes a `GenerationRequest`, returns a `GenerationResult`
        -- no provider-specific fields on either side, and this method
        never writes to Canon or to disk itself (that stays the
        pipeline's job, exactly as `ArtworkProvider.generate()`/
        `VoiceProvider.synthesize()` already never touch Canon)."""
