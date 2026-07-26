# Narrated Reel (v0.73.0)

## What this is

Play mode (Story Visualization, v0.72.0) gets synchronized published
voice playback: scene artwork + narration text + a published voice
take + atmosphere + real timing, playing together as one narrated
story reel. This is the first release where Numeria assembles a real
audiovisual output -- image, spoken audio, and caption together --
from already-governed Canon entities, deliberately stopping short of
full character animation. The six real Detective Derivative origin
scenes now play with Delta narrating each page aloud, timed to the
real length of the generated audio rather than a guessed interval.

## The missing edge, not a new one

`MAY_HAVE_VOICE_LINE` (`Narration -> VoiceLine`) was already
registered in `knowledge/ontology/relationship-types.yaml` back in
v0.70.0 ("Book Composition Pipeline"), with a comment stating exactly
this release's intent: *"optional -- a printed book doesn't need one;
a read-along book does. Gives Numeria a clean path from printed book
to read-along without redesigning the page model."* Nothing in the
ontology needed to change. This release is the first to actually walk
that edge: author real narration-purposed `VoiceLine` records, extend
`numeria_forge.voice.pipeline` to generate real audio for them, and
surface the result in Play mode.

## No new entity type, no duplicated prose

A narration's voice line is a `VoiceLine` -- the same type character
signature lines already use -- not a new entity type. It carries two
pointers: the schema-required `character: {id: ...}` (whose voice
performs the reading; see "Why Delta" below) and a new, optional
`narration: {id: ...}` pointer, the dual-modeled embedded companion to
the formal `MAY_HAVE_VOICE_LINE` edge (the same "leaf entity points
back to what it's about" convention `SceneArtwork.scene`/
`BookPage.narration` already established).

Critically, a narration `VoiceLine`'s `script`/`fallback_text` fields
are left empty. `generate_narration_take()` (new,
`numeria_forge/voice/pipeline.py`) reads the linked `Narration`'s own
`text` field directly at generation time instead -- the read-along
prose is governed in exactly one place, never copied. This mirrors
v0.70.0's own `generate_scene_take()`, which reads a `Scene`'s
`summary`/`visual_action` directly rather than duplicating them onto
`SceneArtwork`.

Everything downstream of the script is the ordinary `VoiceTake`
lifecycle, completely unmodified: a narration `VoiceLine` is still
type `VoiceLine`, so `approve_take()`/`reject_take()`/`publish_take()`/
`list_takes()` all already work -- none of them assume anything about
*why* a `VoiceLine` needs audio, only that it's a `VoiceLine` with
takes pointing at it by id. The resulting relationship stays
`HAS_VOICE_TAKE` (`VoiceLine -> VoiceTake`), not a new type -- unlike
the `SceneArtwork` case (which needed `USES_ARTWORK_TAKE` because
`SceneArtwork` really is a different entity type from `Artwork`), a
narration `VoiceLine` is the *same* type as a character's, so the
existing relationship name already fits.

Not linked via `HAS_VOICE_LINE` (`Character -> VoiceLine`, the edge
Character Studio's voice gallery reads): these are narration lines,
not one of Delta's own spoken signature lines, so they stay out of her
Character Studio gallery, reachable only through the formal
`MAY_HAVE_VOICE_LINE` edge. Verified for real (see below) -- zero
narration `VoiceLine`s leak into Delta's `HAS_VOICE_LINE` edges.

## Why Delta

`VoiceLine`'s schema requires a real `character` pointer (`character`
is in `REQUIRED_FIELDS_BY_TYPE["VoiceLine"]`, unconditionally). No
"Narrator" character exists in the Canon, and adding one was out of
scope for this release. Delta -- the mentor who guides Derivative
through all six scenes and already has her own published signature-
line take (`NUM-VOICE-000002`) -- reads every page, the same way one
consistent narrator voice reads an entire real audiobook regardless of
which characters are speaking within the story itself.

## Backend

`packages/numeria-forge/src/numeria_forge/voice/pipeline.py` --
`generate_narration_take()`, the sibling to `generate_take()`
described above.

`packages/numeria-forge/src/numeria_forge/domain/canon/validation/book_composition.py`
-- new `BookNarrationVoiceValidator` (opt-in, `default_enabled=False`,
category `creative`, same advisory reasoning as `BookMediaValidator`
one media type over): every narration `VoiceLine` resolves to a real,
published, approved `VoiceTake` whose audio file exists on disk;
flags a `Narration` used by some `BookPage` with no narration
`VoiceLine` at all. Never build-blocking -- `MAY_HAVE_VOICE_LINE` is
optional by design. Registered in `validation/registry.py`.

No backend endpoint changes. `/api/media/voice-line/{id}` (v0.66.0)
already resolves to whichever `VoiceTake` has `published: true` for
that `VoiceLine`, generically -- the exact same code path a
character's own "Hear Delta" control already uses. A narration
`VoiceLine` is structurally indistinguishable from a signature-line
one to that endpoint.

## Frontend

`apps/studio/frontend/src/studios/StoryReel/`:

- `storyReelProfile.ts` -- `ReelScene` gains `narrationVoiceLine` and
  `voiceTake` (the published take, resolved by scanning
  `VoiceTake.voice_line.id`, not a denormalized pointer --
  `generate_narration_take()`'s own docstring is explicit that nothing
  writes back onto the `VoiceLine` record itself, so this frontend
  resolution matches the real backend invariant rather than the
  denormalized-pointer shortcut `SceneArtwork.published_take` happens
  to use).
- `PlayMode.tsx` -- a `<audio>` element for the scene's published
  narration take, Play/Pause driving real playback, a "Narrated" badge,
  and a Mute toggle. Timing is real, not guessed: a scene with
  published narration audio advances on the audio's own `ended` event,
  so the page stays on screen for exactly as long as Delta actually
  takes to read it; only a scene with no published narration falls
  back to the previous fixed-interval pacing. `useReducedMotion` still
  governs the fixed-interval fallback's pacing and the shared
  `.numeria-fade-in` crossfade, but has no bearing on audio-driven
  timing -- listening to real narration isn't the kind of motion that
  setting is about.
- `TimelineMode.tsx` -- a small narration-audio indicator on each
  frame that has a published take.

## Verification

`npx tsc -b` passes clean across every changed file.

The real generation pipeline was run end to end, not simulated:
`generate_narration_take()` + `approve_take()` + `publish_take()` for
all 6 real narration `VoiceLine`s, producing 6 real `audio.wav` files
via the existing deterministic `LocalToneSynthesizerProvider` (real,
measurable durations: 18.2s-21.7s per scene). `BookNarrationVoiceValidator`
run against the live Canon reports zero diagnostics.

`storyReelProfile.ts` (plus its two upstream resolvers) was compiled
standalone with `tsc` and run in Node against a live snapshot of the
real Canon (1,071 entities), confirming: all 6 of Book 1's real scenes
resolve both a `narrationVoiceLine` and a published `voiceTake`; every
narration `VoiceLine`'s `character` pointer is Delta
(`NUM-CHR-000002`); every narration `VoiceLine`'s `script` field is
empty (no duplicated prose); every published `VoiceTake` has a real
`duration_seconds` and `approval_status: approved`; and zero narration
`VoiceLine`s appear in Delta's own `HAS_VOICE_LINE` edges. A separate
standalone reimplementation of `media_service.py`'s exact
`_resolve_voice_line()` logic confirmed all 6 narration `VoiceLine`
ids resolve to their real, on-disk audio files the same way
`/api/media/voice-line/{id}` would.

This closes the loop the release brief described: scene artwork
(v0.70.0) + narration text (v0.70.0) + published voice take (new,
this release) + atmosphere (v0.63.0) + real timing (new, this
release) now play together as one narrated story reel, entirely
assembled from already-governed Canon entities -- the proven media
timeline a future storyboard/motion composition release can build on.
