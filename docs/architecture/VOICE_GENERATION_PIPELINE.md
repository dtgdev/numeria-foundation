# Voice Generation Pipeline (v0.64.0)

## What this is

`VOICE_CANON.md` (v0.61.0) built the schema and the foundation for
character audio -- `VoiceLine`, `approval_status`, `provenance`,
versioning, `audio_path`, `fallback_text`, and the Hero's "Hear"
playback control -- but deliberately stopped short of generation
itself, the same "Canon foundation, not the asset pipeline" gap
`ARTWORK_PIPELINE.md` left open for images at v0.52.0. This release
closes that gap for audio: the actual production step.

    VoiceLine -> generate audio -> save candidate -> review
              -> approve -> publish

Kept explicit and reviewable throughout, per the user's own framing of
this release: nothing here generates every line automatically. Every
stage is a separate, individually-invoked function and CLI command --
`forge voice generate <voice_line_id>` always produces exactly one new
candidate for exactly one line, never a batch.

## The `VoiceTake` entity type

A new Canon entity type, `VoiceTake` (prefix `NUM-TAKE`), living under
`knowledge/voice-takes/`. One record per *generation attempt* for a
`VoiceLine`'s audio -- distinct from `VoiceLine` itself, which remains
the character's one canonical line slot. A `VoiceLine` can accumulate
several `VoiceTake`s over its lifetime (draft, rejected, regenerated,
eventually approved and published), the same one-canonical-record-
among-many shape `Artwork` already established for images, applied to
audio takes instead.

```yaml
id: NUM-TAKE-000002
name: Detective Derivative -- Signature Line -- Take 000002 (attempt 2)
type: VoiceTake
status: CANON
version: 1.0.0
slug: detective-derivative-signature-line-take-2

voice_line:
  id: NUM-VOICE-000001

approval_status: approved
published: true

generation:
  provider_id: local-tone-synthesizer
  provider_version: "1.0"
  requested_at: 2026-07-26T01:00:03Z
  attempt_number: 2
  voice_params: {}

audio:
  path: audio.wav
  format: wav
  sample_rate_hz: 22050
  channels: 1
  duration_seconds: 7.69

validation:
  passed: true
  format_ok: true
  sample_rate_ok: true
  duration_ok: true
  reasons: []

notes: ""
```

A new relationship type, `HAS_VOICE_TAKE` (`VoiceLine -> VoiceTake`,
`category: production`), mirrors `HAS_ARTWORK`/`HAS_VOICE_LINE`
exactly and is how `GenerateMissingAssetsStage` resolves a
`VoiceLine`'s takes and a `VoiceTake`'s parent line for template
rendering.

### Two separate state fields, on purpose

`approval_status` (`draft` / `approved` / `rejected`) and `published`
(a bare boolean) are deliberately two separate fields, mirroring
`Artwork`'s own `approval_status` + `portrait_slot` split -- chosen
specifically because the user's own five-stage pipeline lists Approve
and Publish as two distinct steps, not one. A take can be approved
without being published (the winning candidate hasn't been promoted
yet); a take can never be published without first being approved
(`publish_take()` hard-gates on it); a take's `approval_status` can
also independently be `rejected`, the one state `VoiceLine`'s own
`approval_status` never needed since a `VoiceLine` isn't itself a
generation attempt.

Two hard gates enforce the ordering:

- `approve_take()` requires `validation.passed == true` first -- a
  take that failed duration/format validation can never be approved,
  regardless of how review goes.
- `publish_take()` requires `approval_status == "approved"` first --
  an unapproved take, rejected or still draft, can never be published.

`publish_take()` also unpublishes every other take of the same
`VoiceLine` before publishing the new one, so at most one take is ever
published at a time -- the same one-qualifying-record convention
`Artwork`'s `portrait_slot` and `VoiceLine`'s own `line_slot` already
established, resolved at read time rather than by any copy-up or
promotion step.

## The provider adapter: `LocalToneSynthesizerProvider`

`numeria_forge.voice.providers.base.VoiceProvider` is a small ABC
(`provider_id`, `provider_version`, `synthesize(script, voice_params)
-> GeneratedAudio`), deliberately provider-agnostic so a real cloud
adapter (ElevenLabs, OpenAI audio/speech, or similar) can be added
later behind the same interface with zero changes to `pipeline.py`,
the CLI, or the compiler.

v1 ships exactly one adapter, `LocalToneSynthesizerProvider` -- a
fully offline, deterministic, stdlib-only (`wave`/`math`/`hashlib`/
`struct`) "tone per word" WAV synthesizer. Not real speech synthesis:
each word in a script becomes one short sine-wave tone (pitch derived
from a stable hash of the word, duration derived from the word's
length), separated by a brief silence. This produces a real, valid,
playable WAV file with a real measurable duration proportional to the
script's length, and -- critically -- is byte-for-byte deterministic:
the same script and `voice_params` always produce identical audio
bytes, verified directly against real repeated invocations rather than
assumed.

Chosen deliberately over writing untested cloud-API code: this
environment has no outbound network access and no TTS API key exists
anywhere in the repo, so a real cloud adapter could never be verified
here. Building the "actual production step" against a provider that
can never actually run would leave the whole release unverifiable --
the same "prove it for real" discipline this project has followed for
every prior release (always running the real compiler twice, always
diffing real build output).

## Deterministic naming

A take's id is allocated sequentially by scanning existing
`NUM-TAKE-XXXXXX` ids already loaded in the Canon and taking the next
number -- the same allocation scheme every other Canon entity type in
this project uses. Its audio file is always named `audio.<format>`
(`audio.wav` for the one v1 provider) inside its own uniquely-numbered
take directory:

```
knowledge/voice-takes/NUM-TAKE-000002-detective-derivative-signature-line-take-2/
  entity.yaml
  audio.wav
```

Regenerating never overwrites a prior take -- "retry/regenerate" is
simply calling `generate_take()` again, which always allocates a new
take id and a new directory, so a `VoiceLine`'s take history stays a
real, inspectable audit trail rather than a single mutable slot.

## Duration and format validation

`numeria_forge.voice.validation.validate_audio()` runs immediately
after synthesis, before a take's `entity.yaml` is written:

- **Format:** must be one of `SUPPORTED_FORMATS = ("wav",)`.
- **Sample rate:** must be one of `SUPPORTED_SAMPLE_RATES_HZ =
  (16000, 22050, 24000, 44100, 48000)`.
- **Duration:** must fall within `[MIN_DURATION_SECONDS = 0.3,
  MAX_DURATION_SECONDS = 60.0]`.

The result is persisted onto the take's own `validation:` block (not
re-derived later), so `approve_take()`'s hard gate reads it directly
rather than re-running validation.

## The pipeline module: `numeria_forge.voice.pipeline`

Six functions, each doing one real, disk-visible thing, all reading
the Canon fresh via `CanonLoader` on every call rather than holding
stale state:

- `generate_take(knowledge_root, voice_line_id, provider,
  voice_params=None) -> GenerateResult` -- synthesizes audio,
  validates it, writes the take's `entity.yaml` + audio file +
  `HAS_VOICE_TAKE` relationship. Always a new take.
- `approve_take(knowledge_root, take_id) -> CanonEntity` -- hard-gated
  on `validation.passed`.
- `reject_take(knowledge_root, take_id, reason="") -> CanonEntity` --
  also clears `published` if the take was somehow published, since a
  rejected take should never remain live.
- `publish_take(knowledge_root, take_id) -> CanonEntity` -- hard-gated
  on `approval_status == "approved"`; unpublishes every sibling take
  of the same `VoiceLine` first.
- `list_takes(knowledge_root, voice_line_id) -> tuple[CanonEntity, ...]`
  -- every take for a line, sorted by id.

Raises `VoicePipelineError` (one plain exception type, not a
hierarchy) for every precondition failure -- an unknown `VoiceLine` or
`VoiceTake` id, an unapproved publish attempt, an unvalidated approve
attempt -- so every call site (CLI, and any future Studio backend
route) handles failure the same way: catch it, report the message,
exit non-zero.

## CLI: `forge voice`

```
forge voice generate <voice_line_id>    # synthesize a new candidate take
forge voice regenerate <voice_line_id>  # alias for generate -- a fresh attempt
forge voice list <voice_line_id>        # list every take for a line
forge voice approve <take_id>           # approve (requires validation.passed)
forge voice reject <take_id> [--reason] # reject
forge voice publish <take_id>           # publish (requires approval_status=approved)
```

Deliberately has no "generate everything" batch command, matching the
user's own instruction for this release. Mirrors `forge graph`/`forge
curriculum`'s existing `commands/*.py` Typer sub-app pattern
(`commands/voice.py`), wired into `cli.py` as `forge voice`.

## Compiler inclusion: approved (published) audio only

`GenerateMissingAssetsStage`'s `VoiceLine` branch of `_entity_view()`
now resolves two additional fields, via the real `HAS_VOICE_TAKE`
outgoing edge:

- `takes` -- every generated take for this line (any approval status),
  for the rendered record's full audit trail.
- `published_take` -- whichever single take (if any) has `published:
  true`, or `None`. This is the one take actually treated as the
  line's live audio.

A new `VoiceTake` branch resolves the reverse pointer (`voice_line`,
via the incoming `HAS_VOICE_TAKE` edge) plus the take's own
generation/audio/validation data.

Two new sections render on `VOICE_LINE_RECORD.md` (both
`packages/numeria-forge/templates/` and
`packages/numeria-forge/src/numeria_forge/templates/` dual copies,
confirmed byte-identical):

- **Live Audio** -- the published take's path/format/duration if one
  exists, or an honest "no take has been published yet" note.
- **Generated Takes** -- every take, its status, and whether it's
  published.

A new `voice_take_record` artifact (`VOICE_TAKE_RECORD.md.j2`, both
dual copies, registered in `domain/artifacts/builtin.py`) renders one
record per `VoiceTake`, the same "one record per entity" convention
`artwork_record` established.

"Compiler inclusion of approved audio only" is implemented as
resolution, not promotion: nothing copies a take's audio up onto the
`VoiceLine` record itself. The published take is found at compile time
by walking the graph, the same read-time-resolution shape
`resolvePortraitArtwork`/`resolvePrimaryVoiceLine` already use on the
Studio frontend.

## `VoiceGenerationValidator` (opt-in)

A new `CanonValidator`, registered as `default_enabled=False`
(`domain.canon.validation.registry`), checking the *production state*
of `VoiceTake` records -- distinct from `VoiceValidator`, which checks
`VoiceLine` orphan/slot/completeness:

1. At most one `published: true` take per `VoiceLine`. `publish_take()`
   already enforces this at write time; this check catches a record
   ever hand-edited into an inconsistent state.
2. A published take's `approval_status` is `approved`.
3. A published or approved take's audio file actually exists on disk,
   resolved relative to the take's own entity directory.
4. A published take's `validation.passed` is `true`.

Opt-in for the same reason every other brand-new-type validator here
is (`ArtworkValidator`, `VoiceValidator`,
`ProductionPlanningValidator`): today only a handful of
proof-of-concept takes exist, and the pipeline's own hard gates
already prevent most of these states through normal use, so nothing
here should be build-blocking for the real Foundation yet.

## Proof of concept

Four real takes generated against the real Canon via the real
pipeline, for three real `VoiceLine`s:

- **Detective Derivative** (`NUM-VOICE-000001`) -- the full workflow:
  `generate` (`NUM-TAKE-000001`) -> `reject` (reason recorded) ->
  `generate` again (`NUM-TAKE-000002`, a real second attempt) ->
  `approve` -> `publish`.
- **Delta** (`NUM-VOICE-000002`) and **Captain Chain Rule**
  (`NUM-VOICE-000009`) -- `generate` -> `approve` -> `publish`, one
  take each.

All four takes are real `.wav` files on disk under
`knowledge/voice-takes/`, each with a real, sane duration (6.0s-7.7s)
and `validation.passed: true`. `NUM-REL-000623` through
`NUM-REL-000626` are the four real `HAS_VOICE_TAKE` relationships,
continuing the id sequence from the prior content epic's high-water
mark (`NUM-REL-000622`) without collision.

## What this deliberately doesn't do

- No backend static-file-serving route for the generated audio, and no
  `HeroBanner.tsx` change to actually play it in the browser.
  `HeroBanner.tsx`'s `<audio src={primaryVoiceLine?.audioPath}>`
  already exists (v0.61.0) but nothing serves a real file there yet --
  confirmed by grepping the backend for `StaticFiles`/`mount(` and
  finding nothing. None of the user's eight explicit v1 bullet points
  for this release mention browser serving, so this is a natural next
  round rather than pulled into this one, the same "scoped core first"
  precedent `VOICE_CANON.md` and `ARTWORK_PIPELINE.md` both set for
  their own types (schema first, generation later; here, generation
  first, browser playback later).
- No cloud TTS provider -- see "The provider adapter" above.
- No batch/"generate everything" command -- see "What this is" above.

## Verification

Real end-to-end pipeline run against a scratch copy of the Canon:
`generate` -> `reject` -> `regenerate` -> `approve` -> `publish`,
including the auto-unpublish-siblings behavior when a second take is
later approved and published for the same line. A real, direct
`FoundationCompiler().compile()` run (bypassing the `forge` CLI, which
needs `typer`, not installed in this sandbox) against the real
repository, twice, byte-diffed -- identical except the standing
`reports/compile.json` timing/UUID exception every prior determinism
check in this project has documented. `CanonValidationRunner` run
against the full real Canon (966 entities): zero `ERROR`-severity
diagnostics. `VoiceGenerationValidator` and `VoiceValidator` run
directly against the real Canon: zero diagnostics on the real
(consistent) data, and confirmed to correctly flag three real
violations (an unapproved published take, a missing audio file, and
an ambiguous double-published line) when deliberately introduced
against a scratch copy. The tone synthesizer's determinism was
verified directly: two calls with identical `script`/`voice_params`
produce byte-identical `audio_bytes`; a different script produces
different bytes. `typer` remains uninstallable in this sandbox (no
network access), so the CLI itself was verified by AST-parsing
`commands/voice.py`/`cli.py` and by directly exercising the
`pipeline.py` functions every command wraps -- the same limitation and
workaround this project has documented since `forge graph`'s own CLI
work.

This closes the promise `VOICE_CANON.md` left open at v0.61.0: a
character's voice is no longer just a schema and a fallback-text
slot -- it can now have real, reviewed, approved, published audio.
