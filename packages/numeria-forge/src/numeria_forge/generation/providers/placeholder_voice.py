"""`PlaceholderVoiceProvider` -- `LocalToneSynthesizerProvider`
(v0.64.0's own deterministic tone-per-word `VoiceProvider`, see
`numeria_forge.voice.providers.local_tone`) becomes an official
`GenerationProvider` implementation, mirroring
`generation.providers.placeholder_artwork.PlaceholderArtworkProvider`
exactly -- same wrap-don't-replace shape, same
`legacy_voice_provider` escape hatch for
`voice.pipeline.generate_take()`'s unchanged `provider:` parameter.
Simpler than the artwork wrapper: `VoiceProvider.synthesize(script:
str, voice_params: dict)` already takes a plain string, so
`GenerationRequest.prompt` maps directly, no shim object needed."""

from __future__ import annotations

from numeria_forge.generation.errors import UnsupportedCapabilityError
from numeria_forge.generation.provider import DOMAIN_VOICE, GenerationProvider, ProviderCapabilities
from numeria_forge.generation.request import GenerationRequest
from numeria_forge.generation.result import GenerationOutput, GenerationResult
from numeria_forge.voice.providers.base import VoiceProvider
from numeria_forge.voice.providers.local_tone import LocalToneSynthesizerProvider

PROVIDER_ID = "placeholder-voice"


class PlaceholderVoiceProvider(GenerationProvider):
    def __init__(self) -> None:
        self._legacy = LocalToneSynthesizerProvider()

    @property
    def provider_id(self) -> str:
        return PROVIDER_ID

    @property
    def provider_version(self) -> str:
        return self._legacy.provider_version

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(voice=True, supports_seed=False, is_placeholder=True)

    @property
    def legacy_voice_provider(self) -> VoiceProvider:
        """The wrapped `LocalToneSynthesizerProvider`, unchanged --
        `production/handlers.py`'s `_voice_generate_handler()` reads
        this rather than importing `LocalToneSynthesizerProvider`
        directly."""

        return self._legacy

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not self.capabilities.supports_domain(request.domain):
            raise UnsupportedCapabilityError(
                f"'{self.provider_id}' does not support domain "
                f"'{request.domain}' (supports: {DOMAIN_VOICE})"
            )

        voice_params: dict = dict(request.metadata.get("voice_params") or {})

        try:
            generated = self._legacy.synthesize(request.prompt.strip(), voice_params)
        except Exception as error:  # noqa: BLE001 -- ordinary provider failure becomes a result, not a raise; see GenerationProvider.generate()'s docstring.
            return GenerationResult(success=False, diagnostics=(str(error),))

        output = GenerationOutput(
            kind=generated.format,
            data=generated.audio_bytes,
            media_type=f"audio/{generated.format}",
            metadata={
                "sample_rate_hz": generated.sample_rate_hz,
                "channels": generated.channels,
                "duration_seconds": generated.duration_seconds,
            },
        )
        return GenerationResult(
            success=True,
            outputs=(output,),
            metadata={
                "provider_id": self.provider_id,
                "provider_version": self.provider_version,
            },
        )
