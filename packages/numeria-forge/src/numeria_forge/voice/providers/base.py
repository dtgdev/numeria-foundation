"""Provider abstraction for VoiceTake audio generation (v0.64.0 --
"Voice Generation Pipeline").

`VoiceProvider` is the seam a real cloud TTS adapter (ElevenLabs,
OpenAI's audio/speech endpoint, ...) plugs into later. This release
ships exactly one concrete adapter (`LocalToneSynthesizerProvider`,
see `local_tone.py`) deliberately not a cloud API -- this sandbox has
no outbound network access and no TTS API key is configured anywhere
in this repo, so a cloud adapter could be written but never actually
run or verified here. The interface itself is provider-agnostic:
nothing in `numeria_forge.voice.pipeline`, the `forge voice` CLI, or
the compiler's VoiceTake handling assumes which provider produced a
given take -- only `generation.provider`/`generation.provider_version`
on the resulting record say so.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class GeneratedAudio:
    """The raw result of one `VoiceProvider.synthesize()` call --
    everything `pipeline.generate_take()` needs to write the take's
    audio file and validate/describe it, before any Canon entity
    exists yet."""

    audio_bytes: bytes
    format: str
    sample_rate_hz: int
    channels: int
    duration_seconds: float


class VoiceProvider(ABC):
    """One text-to-audio backend.

    `provider_id`/`provider_version` are recorded verbatim into every
    VoiceTake's `generation:` block -- required generation metadata,
    not optional bookkeeping, so a compiled record always shows
    exactly which provider (and which version of it) produced a given
    take.
    """

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """A short, stable identifier (e.g. `"local-tone-synthesizer"`)
        -- used both in `generation.provider` and as the `--provider`
        CLI flag's value."""

    @property
    @abstractmethod
    def provider_version(self) -> str:
        """The provider adapter's own version string, independent of
        this package's version -- a provider can change its synthesis
        behavior (and therefore its version) without a new Forge
        release."""

    @abstractmethod
    def synthesize(self, script: str, voice_params: dict) -> GeneratedAudio:
        """Produce real audio for `script`. `voice_params` is whatever
        this provider chooses to accept (frequency, speed, a cloud
        provider's own voice-id, ...) -- `pipeline.generate_take()`
        never inspects its contents, only records them verbatim into
        `generation.voice_params` for later audit."""
