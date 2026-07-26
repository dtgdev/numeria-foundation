# Production TTS Provider (v0.74.0)

## What this is

The first real cloud `VoiceProvider` adapter: `OpenAITTSProvider`,
calling OpenAI's `audio.speech` endpoint (`gpt-4o-mini-tts` by
default). `LocalToneSynthesizerProvider` (v0.64.0) remains exactly as
it was -- the offline/test provider, still the CLI's default -- this
release is additive, not a replacement. Selecting a provider is now
`forge voice generate NUM-VOICE-000020 --provider openai-tts --param
voice=coral`; every other command (`list`/`approve`/`reject`/
`publish`) is untouched, since none of them ever called a provider in
the first place.

This closes the gap the user raised directly: v0.73.0's "Narrated
Reel" plays real, synchronized audio, but that audio was
`LocalToneSynthesizerProvider`'s deterministic tone-per-word
placeholder, not real speech. `OpenAITTSProvider` is the real speech
adapter `base.py`'s own docstring named as the intended next step back
in v0.64.0.

## Exactly what changed, against the user's own list

The user's brief listed six things that should require *no* changes.
All six held:

- **`pipeline.py`** -- `generate_take()`/`generate_narration_take()`
  are byte-for-byte unchanged. Both already called
  `provider.synthesize(script, voice_params)` generically and recorded
  `provider.provider_id`/`provider_version` verbatim; neither has ever
  known or cared which provider produced a take.
- **Approval and publication rules** -- `approve_take()`/
  `reject_take()`/`publish_take()` are unchanged; they operate on
  `VoiceTake` records by id, never inspecting how the audio was made.
- **The compiler** -- VoiceTake resolution (published-only inclusion)
  is unchanged; a take is a take regardless of provider.
- **Reel playback** -- `PlayMode.tsx`'s `<audio>` element streams
  whatever file `/api/media/voice-line/{id}` resolves to; it has never
  known or needed to know which provider generated that file.
- **The `VoiceTake` entity** -- schema unchanged. `generation.provider_id`
  now reads `"openai-tts"` instead of `"local-tone-synthesizer"` for
  takes generated this way -- the mechanism that field always existed
  for.
- **The Narration -> VoiceLine relationship** -- `MAY_HAVE_VOICE_LINE`
  is untouched; this release doesn't touch narration authoring at all,
  only how a `VoiceLine`'s takes get their audio.

What's actually new is scoped to exactly the two places the user
called out: the provider adapter itself, and provider configuration.

## The adapter

`packages/numeria-forge/src/numeria_forge/voice/providers/openai_tts.py`
-- `OpenAITTSProvider(VoiceProvider)`, `provider_id = "openai-tts"`.

- Reads `OPENAI_API_KEY` from the environment at construction time
  (the OpenAI SDK's own convention), fails fast with a clear
  `OpenAITTSProviderError` if it's unset -- this codebase never asks
  for, sees, stores, or forwards the key anywhere else.
- Imports the `openai` package lazily, inside the method that needs
  it, not at module top level -- `numeria_forge.voice.providers`
  (and everything downstream: the CLI, the pipeline) keeps importing
  cleanly whether or not the `openai` extra is installed. Only
  actually selecting `--provider openai-tts` requires it.
- Requests `response_format="wav"` explicitly, so `voice/validation.py`'s
  `SUPPORTED_FORMATS = ("wav",)` needed no change.
- Never assumes OpenAI's sample rate/channel count/duration -- parses
  the real returned WAV header via the stdlib `wave` module, the same
  self-describing approach `LocalToneSynthesizerProvider` already
  uses.
- `voice_params` (the same generic dict `generate_take()` already
  threaded through and recorded verbatim, previously used by nothing)
  is where a caller sets `voice`/`model`/`speed`/`instructions` --
  the adapter never hardcodes a single voice or model. `instructions`
  (tone/style steering) is only forwarded to models that support it;
  OpenAI's own `tts-1`/`tts-1-hd` reject it outright, so the adapter
  withholds it from those two automatically rather than sending a
  request guaranteed to fail.
- Defensive response-byte extraction: OpenAI's Python SDK exposes a
  binary response wrapper whose exact attribute (`.content`, `.read()`,
  or `.write_to_file(path)`) has shifted across SDK versions and
  streaming vs. non-streaming call styles (confirmed against OpenAI's
  own `openai-python` repository). The adapter tries all three, in
  order, rather than committing to one -- see the module's own
  docstring for the reasoning.

## Configuration

`forge voice generate <voice_line_id> [--provider local-tone-synthesizer|openai-tts] [--param key=value ...]`

`--provider` defaults to `local-tone-synthesizer` -- every existing
invocation, script, and piece of documentation keeps working exactly
as before with zero flags added. `--param` is a repeatable, fully
generic `key=value` pass-through into `voice_params`; the CLI itself
stays provider-agnostic (it never grows an OpenAI-specific `--voice`
flag) -- e.g. `--param voice=coral --param model=gpt-4o-mini-tts
--param instructions="warm, unhurried, storybook narrator"`.

`packages/numeria-forge/pyproject.toml` gained one new optional extra:
`openai = ["openai>=1.0"]`. The base package install is unaffected;
`pip install numeria-forge[openai]` (or a bare `pip install openai`
alongside it) is only needed to actually use `--provider openai-tts`.

## Verification

**Never run against the real OpenAI API.** This sandbox has no
outbound network access (`curl https://api.openai.com` and `pip
install openai` both fail with a 403 proxy error, confirmed directly;
`import openai` raises `ModuleNotFoundError`), so no genuine live call
was possible here -- the same constraint `LocalToneSynthesizerProvider`
(v0.64.0) was originally built to work around. What *was* verified,
for real, in this sandbox:

- `ast.parse` on every new/changed file.
- `OpenAITTSProvider.synthesize()` called directly against a stubbed
  `openai` module (`sys.modules["openai"]` replaced with a fake client)
  returning a real, valid WAV file, across all three response-wrapper
  shapes the adapter defends against (`.content`, `.read()`,
  `.write_to_file()`) -- all three produce byte-identical output and
  correct `sample_rate_hz`/`channels`/`duration_seconds` parsed from
  the real WAV header.
- Error paths: missing `OPENAI_API_KEY`, empty script, a script over
  OpenAI's 4096-character limit, and the `instructions` param being
  correctly withheld from `tts-1`/`tts-1-hd` but forwarded to
  `gpt-4o-mini-tts`.
- The real, unmodified `pipeline.generate_take()` -> `validate_audio()`
  -> `approve_take()` -> `publish_take()` lifecycle run end to end
  against a temporary copy of the real Canon, using the stubbed
  provider -- proving the pipeline genuinely needs no changes, not
  just that it wasn't edited.
- The real `forge voice generate` CLI command itself (via Typer's own
  `CliRunner`, with real `typer`/`rich` loaded from this repo's
  existing `.venv`): both the default provider (unchanged output,
  confirming zero regression) and `--provider openai-tts --param
  voice=coral --param model=gpt-4o-mini-tts` (confirming the new flags
  reach the adapter correctly end to end through the real CLI parser).
- `pytest` itself could not be run in this sandbox for this package
  (`import pytest` fails with an `OSError: [Errno 35] Resource
  deadlock avoided` reading this repo's `.venv`, a pre-existing mount
  limitation on this checkout, unrelated to this release's code) --
  worked around with the direct-import verification above instead.

**What must still happen before shipping**: a genuine smoke test
against the real OpenAI API, run locally by whoever deploys this, with
their own `OPENAI_API_KEY` set --
`forge voice generate <voice_line_id> --provider openai-tts --param
voice=coral`, then listening to the resulting `audio.wav`. This has
not been done and cannot honestly be claimed to have been done from
here.

## v0.74.1 patch -- real bug found by the first live smoke test

The first real run against the live OpenAI API (`forge voice generate
NUM-VOICE-000001 --provider openai-tts --param voice=coral`, run
locally, exactly the smoke test this doc calls for) generated real
audio successfully -- and then failed validation with
`duration 89478.485s is outside the allowed range [0.3, 60.0]s`.

Root cause: OpenAI's non-streaming `audio/speech` response writes a
WAV header whose `data` chunk declares a placeholder "unknown length"
size (`0xFFFFFFFE`) rather than the real byte count -- it doesn't know
the final size at the moment it writes the header. `wave.getnframes()`
trusted that declared size outright, computing `2147483647` frames at
24kHz -- 89,478.485 seconds, i.e. a few seconds of real speech
misreported as roughly a day of audio. This could never have been
caught by mocked-network testing alone (the mock in this release's
original verification used a well-formed, honestly-sized WAV, exactly
matching the class of bug a live smoke test exists to catch).

Fix: `openai_tts.py` still reads `channels`/`sample_rate_hz` from the
WAV header via `wave` (those fields were correct), but duration is now
computed from `_wav_data_length()` -- the real number of bytes present
in the response after the `data` chunk, found by walking RIFF chunks
and using the *actual* remaining buffer length rather than trusting
the chunk's own declared size. Verified against both a reproduction of
the exact corrupted header the live call produced (recovers the true
~1.7s duration instead of 89,478.485s) and a normal, honestly-sized
WAV (unchanged, correct behavior -- no regression for well-behaved
responses).

## v0.74.2 -- generate-narration CLI command

While testing v0.74.1 against the real API, regenerating one of the
six real narration VoiceLines (`NUM-VOICE-000020`-`000025`, see
`NARRATED_REEL.md`, v0.73.0) hit `VoiceLine has no script or
fallback_text to synthesize`. Root cause: those VoiceLines
deliberately carry no script of their own -- `pipeline.py`'s
`generate_narration_take()` (added in v0.73.0) reads the linked
Narration's own text at generation time instead -- but no CLI command
ever called that function. `forge voice generate` only ever called
`generate_take()`. This was a real, pre-existing gap in v0.73.0's CLI
surface, not something v0.74.0/v0.74.1 introduced, but it directly
blocked doing the one thing this whole release exists for: replacing
the Narrated Reel's placeholder tone audio with real speech.

Added `forge voice generate-narration <voice_line_id>` (and a
`regenerate-narration` alias, mirroring `generate`/`regenerate`),
wired to the existing, unmodified `generate_narration_take()`. Same
`--provider`/`--param`/`--path`/`--json` flags as `generate`; same
draft -> approve -> publish lifecycle afterward
(`forge voice approve`/`publish` already work on any VoiceTake
regardless of how it was generated, narration or not).

Verified via Typer's `CliRunner` against a temp copy of the real Canon:
`generate-narration` against a real narration VoiceLine with the
default provider, followed by `approve`/`publish` on the resulting
take; and `generate-narration --provider openai-tts --param voice=coral`
against a second real narration VoiceLine with a stubbed `openai`
module, confirming the new command reaches the OpenAI adapter
correctly end to end.

## Deliberately deferred

ElevenLabs, per the user's own instruction: attractive for expressive,
per-character narration (distinct voices for Delta, Detective
Derivative, Captain Integral, Lady Limit, a narrator), but scoped as a
second adapter for a future release rather than coupling this release
to two cloud vendors at once. `VoiceProvider` needed no changes to
support `OpenAITTSProvider`, so it needs none to support a future
`ElevenLabsProvider` either -- the same registry entry in
`commands/voice.py`'s `_provider()` is where it would plug in.
