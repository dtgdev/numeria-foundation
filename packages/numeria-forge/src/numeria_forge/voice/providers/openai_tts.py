"""`OpenAITTSProvider` -- the first real cloud `VoiceProvider` adapter
(v0.74.0, "Production TTS Provider"), plugging into the same
provider-agnostic seam `base.py` named as its intended next step back
in v0.64.0. `LocalToneSynthesizerProvider` remains the offline/test
provider, unchanged -- this adapter is additive, not a replacement.

Reads `OPENAI_API_KEY` from the environment, the OpenAI SDK's own
standard convention: nothing in this codebase ever asks for, sees, or
stores the key itself. Calls OpenAI's audio/speech endpoint
(`client.audio.speech.create(...)`), requests `response_format="wav"`
so the existing `voice/validation.py`'s `SUPPORTED_FORMATS = ("wav",)`
needs no change, and parses the *real* returned WAV header via the
stdlib `wave` module to populate `sample_rate_hz`/`channels` --
`duration_seconds` is computed from the actual number of audio bytes
received, not the WAV header's own declared data-chunk size, since a
real live call confirmed OpenAI's non-streaming response writes a
placeholder "unknown length" value there (see `_wav_data_length()`).
Never assumed or hardcoded, mirroring `LocalToneSynthesizerProvider`'s
own self-describing approach.

This sandbox has no outbound network access and the `openai` package
cannot be installed here (confirmed: `pip install openai` and
`curl https://api.openai.com` both fail with a 403 proxy error) -- so
this adapter has been verified structurally (interface conformance)
and with a mocked-network integration test (stubbing the `openai`
module so `pipeline.generate_take()`/`generate_narration_take()`'s
real, unmodified code path can be proven end-to-end), but never
actually run against the real OpenAI API from here. A genuine live
smoke test must be run by whoever deploys this, locally, with their
own `OPENAI_API_KEY` set.
"""

from __future__ import annotations

import os
import tempfile
import wave
from io import BytesIO

from numeria_forge.voice.providers.base import GeneratedAudio, VoiceProvider

DEFAULT_MODEL = "gpt-4o-mini-tts"
DEFAULT_VOICE = "alloy"

# Models that predate style-steering and reject the `instructions`
# parameter outright (a hard API error, not a silent no-op) -- this
# adapter must not send it to them even if a caller's voice_params
# includes one.
MODELS_WITHOUT_INSTRUCTIONS = {"tts-1", "tts-1-hd"}

MAX_INPUT_CHARACTERS = 4096


class OpenAITTSProviderError(RuntimeError):
    """Raised for adapter-level setup problems (e.g. a missing API key
    or an oversized script) -- distinct from whatever exception the
    `openai` SDK itself raises for a real API-level failure (auth,
    rate limit, ...), which this adapter deliberately lets propagate
    unwrapped so the SDK's own message reaches the caller unaltered."""


class OpenAITTSProvider(VoiceProvider):
    """Real cloud TTS via OpenAI's `audio.speech` endpoint.

    `model`/`default_voice` are this adapter's own defaults, used
    whenever a `synthesize()` call's `voice_params` dict doesn't
    specify a request-level `model`/`voice` value -- callers can
    override either per take via `voice_params` without constructing
    a new provider. `api_key` defaults to reading `OPENAI_API_KEY`
    from the environment; pass it explicitly only for testing, never
    from anything that reads user input.
    """

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        default_voice: str = DEFAULT_VOICE,
        api_key: str | None = None,
    ) -> None:
        self._model = model
        self._default_voice = default_voice
        self._api_key = api_key or os.environ.get("OPENAI_API_KEY")

        if not self._api_key:
            raise OpenAITTSProviderError(
                "OPENAI_API_KEY is not set. Export it in your own shell "
                "environment before selecting the openai-tts provider "
                "-- this adapter reads the key from the environment "
                "only, and never asks for or stores it itself."
            )

    @property
    def provider_id(self) -> str:
        return "openai-tts"

    @property
    def provider_version(self) -> str:
        return "1.0"

    def _client(self):
        # Imported lazily, inside the method rather than at module
        # top-level, so `numeria_forge.voice.providers` -- and
        # everything downstream of it, the CLI and the pipeline --
        # keeps importing cleanly for anyone who hasn't installed the
        # optional `openai` extra (`pip install numeria-forge[openai]`).
        # Only actually selecting this provider requires the
        # dependency to be present.
        try:
            import openai
        except ImportError as error:
            raise OpenAITTSProviderError(
                "The 'openai' package is not installed. Install it "
                "with `pip install numeria-forge[openai]` (or "
                "`pip install openai` directly) to use the openai-tts "
                "provider."
            ) from error

        return openai.OpenAI(api_key=self._api_key)

    def synthesize(self, script: str, voice_params: dict) -> GeneratedAudio:
        script = script.strip()

        if not script:
            raise OpenAITTSProviderError("Cannot synthesize empty script text.")

        if len(script) > MAX_INPUT_CHARACTERS:
            raise OpenAITTSProviderError(
                f"Script is {len(script)} characters, exceeding OpenAI's "
                f"{MAX_INPUT_CHARACTERS}-character input limit for a "
                "single speech request."
            )

        model = str(voice_params.get("model", self._model))
        voice = str(voice_params.get("voice", self._default_voice))

        request_kwargs: dict = {
            "model": model,
            "voice": voice,
            "input": script,
            # Requested explicitly so the existing
            # voice/validation.py's SUPPORTED_FORMATS = ("wav",) needs
            # no change for this provider's output.
            "response_format": "wav",
        }

        if "speed" in voice_params:
            request_kwargs["speed"] = float(voice_params["speed"])

        instructions = voice_params.get("instructions")
        if instructions and model not in MODELS_WITHOUT_INSTRUCTIONS:
            request_kwargs["instructions"] = str(instructions)

        client = self._client()
        response = client.audio.speech.create(**request_kwargs)
        audio_bytes = _extract_audio_bytes(response)

        # channels/sample_width/sample_rate are read from the WAV
        # header via the stdlib `wave` module -- those fields are
        # reliable. Duration is NOT taken from `wave.getnframes()`,
        # though: confirmed against a real response from this
        # endpoint that OpenAI's non-streaming audio/speech WAV header
        # writes a placeholder "unknown length" value into the data
        # chunk's declared size (it doesn't know the final size when
        # it writes the header), which `wave.getnframes()` trusts
        # blindly -- producing a wildly wrong multi-hour duration for
        # a few seconds of real audio. `_wav_data_length()` instead
        # measures the real number of bytes actually received.
        with wave.open(BytesIO(audio_bytes), "rb") as wav_file:
            channels = wav_file.getnchannels()
            sample_rate_hz = wav_file.getframerate()
            sample_width_bytes = wav_file.getsampwidth()

        real_data_length = _wav_data_length(audio_bytes)
        frame_size = channels * sample_width_bytes
        frame_count = real_data_length // frame_size if frame_size else 0
        duration_seconds = (
            frame_count / float(sample_rate_hz) if sample_rate_hz else 0.0
        )

        return GeneratedAudio(
            audio_bytes=audio_bytes,
            format="wav",
            sample_rate_hz=sample_rate_hz,
            channels=channels,
            duration_seconds=round(duration_seconds, 3),
        )


def _extract_audio_bytes(response) -> bytes:
    """Pull raw bytes out of whatever the SDK's non-streaming
    `audio.speech.create(...)` call returns.

    Confirmed from OpenAI's own `openai-python` repository
    (`examples/audio.py`): the *streaming* variant
    (`with_streaming_response.create(...)`, used as a context manager)
    exposes `.stream_to_file(path)`. The plain, non-streaming response
    this adapter calls is documented as a binary response wrapper
    exposing a `.content` property with the raw bytes, with `.read()`
    and `.write_to_file(path)` as the SDK's other supported ways to
    reach the same bytes across recent versions. Tried here in order,
    defensively -- this adapter has never been run against the real
    API in this network-less sandbox (see module docstring), so
    guarding against SDK response-wrapper differences across versions
    is safer than committing to exactly one access pattern.
    """

    content = getattr(response, "content", None)
    if content:
        return content

    read = getattr(response, "read", None)
    if callable(read):
        return read()

    write_to_file = getattr(response, "write_to_file", None)
    if callable(write_to_file):
        with tempfile.NamedTemporaryFile(suffix=".wav") as handle:
            write_to_file(handle.name)
            handle.seek(0)
            return handle.read()

    raise OpenAITTSProviderError(
        "Could not extract audio bytes from the OpenAI SDK's response "
        f"object ({type(response)!r}); none of .content / .read() / "
        ".write_to_file() were available on it."
    )


def _wav_data_length(audio_bytes: bytes) -> int:
    """The real number of PCM data bytes in `audio_bytes`, found by
    walking RIFF chunks to the `data` chunk and using however many
    bytes actually follow it in the buffer -- *not* the chunk's own
    declared size field.

    Confirmed against a real response from OpenAI's audio/speech
    endpoint: its non-streaming WAV output writes the `data` chunk's
    declared size as a placeholder near `0xFFFFFFFF` (an "unknown
    length, more to come" marker some streaming encoders use, written
    before the true length is known), not the real byte count. Trust
    the buffer's actual length instead, clamped by whichever is
    smaller of the declared size and the bytes actually present."""

    if audio_bytes[0:4] != b"RIFF" or audio_bytes[8:12] != b"WAVE":
        raise OpenAITTSProviderError(
            "OpenAI's response was not a valid WAV file (missing "
            "RIFF/WAVE header)."
        )

    pos = 12
    while pos + 8 <= len(audio_bytes):
        chunk_id = audio_bytes[pos : pos + 4]
        declared_size = int.from_bytes(audio_bytes[pos + 4 : pos + 8], "little")
        data_start = pos + 8

        if chunk_id == b"data":
            return min(declared_size, len(audio_bytes) - data_start)

        # Chunks are word-aligned: a chunk with an odd declared size
        # has one padding byte after it.
        pos = data_start + declared_size + (declared_size % 2)

    raise OpenAITTSProviderError(
        "OpenAI's response WAV had no 'data' chunk."
    )
