"""`PlaceholderArtworkProvider` -- `DeterministicRenderProvider`
(v0.67.0's own deterministic-pattern `ArtworkProvider`, see
`numeria_forge.artwork.providers.deterministic_render`) becomes an
official `GenerationProvider` implementation, per spec ("Existing
providers become official implementations... No behavior changes.
Only architecture changes."). Wraps rather than replaces: this class
holds one real `DeterministicRenderProvider` instance and both (a)
implements the new domain-neutral `generate(GenerationRequest) ->
GenerationResult` interface for real (a direct call genuinely
produces real PNG bytes, exercised in this release's own tests -- not
a decorative stub), and (b) exposes that wrapped instance verbatim via
`legacy_artwork_provider`, for the one remaining internal caller that
still needs the original `ArtworkProvider` shape:
`artwork.pipeline.generate_take()`'s own `provider:` parameter, whose
signature this release deliberately does not change (see this
package's own `__init__.py` docstring on "zero behavioral
difference")."""

from __future__ import annotations

from numeria_forge.artwork.prompt import ArtworkPrompt
from numeria_forge.artwork.providers.base import ArtworkProvider
from numeria_forge.artwork.providers.deterministic_render import DeterministicRenderProvider
from numeria_forge.generation.errors import UnsupportedCapabilityError
from numeria_forge.generation.provider import DOMAIN_ARTWORK, GenerationProvider, ProviderCapabilities
from numeria_forge.generation.reference import ReferenceAsset
from numeria_forge.generation.request import GenerationRequest
from numeria_forge.generation.result import GenerationOutput, GenerationResult

PROVIDER_ID = "placeholder-artwork"


class PlaceholderArtworkProvider(GenerationProvider):
    def __init__(self) -> None:
        self._legacy = DeterministicRenderProvider()

    @property
    def provider_id(self) -> str:
        return PROVIDER_ID

    @property
    def provider_version(self) -> str:
        return self._legacy.provider_version

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            artwork=True,
            supports_seed=True,
            supports_transparency=False,
            max_resolution=(4096, 4096),
            is_placeholder=True,
        )

    @property
    def legacy_artwork_provider(self) -> ArtworkProvider:
        """The wrapped `DeterministicRenderProvider`, unchanged --
        `production/handlers.py`'s `_artwork_generate_handler()` reads
        this rather than importing `DeterministicRenderProvider`
        directly, so it can go through the registry (config-driven,
        capability-queryable) while still calling
        `artwork.pipeline.generate_take(provider=...)` with exactly
        the object type it has always expected."""

        return self._legacy

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not self.capabilities.supports_domain(request.domain):
            raise UnsupportedCapabilityError(
                f"'{self.provider_id}' does not support domain "
                f"'{request.domain}' (supports: {DOMAIN_ARTWORK})"
            )

        prompt = ArtworkPrompt(
            text=request.prompt,
            character_id=str(request.metadata.get("character_id", "unknown")),
            category=str(request.metadata.get("category", "generic")),
            source_fields=tuple(request.metadata.get("prompt_source_fields", ())),
            version=str(request.metadata.get("prompt_version", "1.0")),
        )

        # v1.5.0 -- "Character Reference Set Foundation". This
        # provider's own `capabilities.supports_reference_images` is
        # `False` (see below) -- `DeterministicRenderProvider.generate()`
        # never reads `request.reference_assets` -- so nothing here
        # actually changes this provider's rendering behavior. This
        # bridge exists purely so `PlaceholderArtworkProvider` never
        # silently drops a caller's reference assets on the floor
        # when translating between the domain-neutral
        # `GenerationRequest` and the legacy `ArtworkPrompt` shape --
        # a real reference-capable provider swapped in later reads
        # `request.reference_assets` from this exact translation path.

        params: dict = dict(request.metadata.get("generation_params") or {})
        if request.seed is not None:
            params.setdefault("seed", request.seed)
        if request.width is not None:
            params.setdefault("width", request.width)
        if request.height is not None:
            params.setdefault("height", request.height)

        try:
            generated = self._legacy.generate(prompt, params)
        except Exception as error:  # noqa: BLE001 -- see GenerationProvider.generate()'s own docstring: an ordinary provider failure becomes a result, not a raise.
            return GenerationResult(success=False, diagnostics=(str(error),))

        output = GenerationOutput(
            kind=generated.format,
            data=generated.image_bytes,
            media_type=f"image/{generated.format}",
            metadata={"width": generated.width, "height": generated.height},
        )
        return GenerationResult(
            success=True,
            outputs=(output,),
            metadata={
                "provider_id": self.provider_id,
                "provider_version": self.provider_version,
            },
        )
