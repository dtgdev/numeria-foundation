"""`LocalToneSynthesizerProvider` -- the one `VoiceProvider` adapter
shipped in v0.64.0 ("Voice Generation Pipeline").

Why local and not a cloud TTS API: this sandbox has no outbound
network access (confirmed repeatedly across this project's history --
`pip`/`npm install` both fail with a 403/ProxyError) and no API key
for any TTS vendor is configured anywhere in this repo. Building the
pipeline's "actual production step" -- real generated audio bytes,
real duration/format validation, a real generate/review/approve/
publish workflow -- against a provider that can never actually run
here would leave the entire release unverifiable, the same reasoning
that ruled out a live browser check for v0.62's CSS work and a real
`vite build` for v0.63's frontend work. `VoiceProvider` (`base.py`) is
provider-agnostic; a real cloud adapter can be added later behind the
same interface without touching `pipeline.py`, the CLI, or the
compiler.

Not real speech synthesis. Deterministic tone-per-word audio: each
word in the script becomes one short sine-wave tone (pitch derived
from a stable hash of the word, duration derived from the word's
length), separated by a brief silence -- audibly distinguishes one
script from another, produces a real, valid, playable WAV file with a
real measurable duration proportional to the script's length, and --
critically for reproducibility and testing -- is byte-for-byte
deterministic: the same script and voice_params always produce the
exact same audio bytes, never a random draw. A character's
`base_frequency_hz` (derived from a hash of their own character id,
see `pipeline.generate_take()`) gives each character a consistent
pitch across every take of theirs, a small but real nod toward a
distinct "voice" per character even before real speech synthesis
exists.
"""

from __future__ import annotations

import hashlib
import math
import struct
import wave
from io import BytesIO

from numeria_forge.voice.providers.base import GeneratedAudio, VoiceProvider

SAMPLE_RATE_HZ = 22050
CHANNELS = 1
SAMPLE_WIDTH_BYTES = 2  # 16-bit PCM

WORD_GAP_SECONDS = 0.08
SECONDS_PER_CHARACTER = 0.09
MIN_WORD_SECONDS = 0.18
MAX_WORD_SECONDS = 1.2

DEFAULT_BASE_FREQUENCY_HZ = 220.0  # A3
AMPLITUDE = 0.4  # of full scale -- keeps headroom, avoids clipping
FADE_SECONDS = 0.005  # 5ms linear fade in/out per tone, avoids a click


def _word_frequency_hz(word: str, base_frequency_hz: float) -> float:
    """A stable, deterministic pitch for `word`: hash its lowercase
    text to a semitone offset within one octave above
    `base_frequency_hz` (0-11 semitones), so different words reliably
    read as different tones without ever being random."""

    digest = hashlib.sha256(word.lower().encode("utf-8")).digest()
    semitone_offset = digest[0] % 12
    return base_frequency_hz * (2 ** (semitone_offset / 12))


def _word_duration_seconds(word: str) -> float:
    raw = len(word) * SECONDS_PER_CHARACTER
    return max(MIN_WORD_SECONDS, min(MAX_WORD_SECONDS, raw))


def _tone_samples(frequency_hz: float, duration_seconds: float) -> list[int]:
    sample_count = int(SAMPLE_RATE_HZ * duration_seconds)
    fade_samples = max(1, int(SAMPLE_RATE_HZ * FADE_SECONDS))
    samples: list[int] = []

    for n in range(sample_count):
        angle = 2 * math.pi * frequency_hz * (n / SAMPLE_RATE_HZ)
        value = math.sin(angle)

        if n < fade_samples:
            value *= n / fade_samples
        elif n > sample_count - fade_samples:
            value *= (sample_count - n) / fade_samples

        samples.append(int(value * AMPLITUDE * 32767))

    return samples


def _silence_samples(duration_seconds: float) -> list[int]:
    return [0] * int(SAMPLE_RATE_HZ * duration_seconds)


class LocalToneSynthesizerProvider(VoiceProvider):
    @property
    def provider_id(self) -> str:
        return "local-tone-synthesizer"

    @property
    def provider_version(self) -> str:
        return "1.0"

    def synthesize(self, script: str, voice_params: dict) -> GeneratedAudio:
        base_frequency_hz = float(
            voice_params.get("base_frequency_hz", DEFAULT_BASE_FREQUENCY_HZ)
        )

        words = script.split() or ["..."]
        all_samples: list[int] = []

        for index, word in enumerate(words):
            frequency = _word_frequency_hz(word, base_frequency_hz)
            duration = _word_duration_seconds(word)
            all_samples.extend(_tone_samples(frequency, duration))

            if index < len(words) - 1:
                all_samples.extend(_silence_samples(WORD_GAP_SECONDS))

        buffer = BytesIO()

        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(CHANNELS)
            wav_file.setsampwidth(SAMPLE_WIDTH_BYTES)
            wav_file.setframerate(SAMPLE_RATE_HZ)
            wav_file.writeframes(struct.pack(f"<{len(all_samples)}h", *all_samples))

        return GeneratedAudio(
            audio_bytes=buffer.getvalue(),
            format="wav",
            sample_rate_hz=SAMPLE_RATE_HZ,
            channels=CHANNELS,
            duration_seconds=round(len(all_samples) / SAMPLE_RATE_HZ, 3),
        )
