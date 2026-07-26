# Reel Composition Pipeline (v0.75.0)

## What this is

A canonical, compiled timeline model for a Book's narrated playback.
Before this release, "timing" only existed at runtime, inside the
browser: `PlayMode.tsx` (Story Visualization, v0.72.0; Narrated Reel,
v0.73.0) resolves each scene's artwork, caption, and published voice
take live over the API on every page load, and derives per-scene
duration from a real `<audio>` element's `ended` event as it plays.
That's real, correct behavior -- but it's also the *only* place the
timeline exists. Nothing durable records "frame 3 starts at 32.3s and
lasts 17.25s" outside of a live browser tab mid-playback.

This release introduces a first-class `Reel` Canon entity and a
compiler stage that resolves, times, and writes that timeline as a
real build artifact: `build/reels/<reel_id>/manifest.json` and
`reel.html`. The brief this release works from described the shape as
a chain:

    Book -> Reel -> Scene Timing -> Caption Timeline -> Voice Timeline
    -> Artwork Timeline -> Manifest

The output is deliberately still HTML, not MP4 or any other binary
video format -- getting the *canonical timeline model* right (a real,
governed, deterministic record of what plays when) is this release's
whole job. A future release could point a real video/animation
exporter at this same `manifest.json` without needing to re-derive
scene timing from scratch; that exporter does not exist yet and is
out of scope here.

## Why one `TimelineFrame`, not four parallel arrays

The chain above names what a frame's fields ARE -- a scene's timing,
its caption, its voice reference, its artwork reference -- not four
separate data structures a compiler would have to keep in lockstep by
index. `TimelineFrame` (`numeria_forge/reel/models.py`) is one
resolved view model per frame, the same single-composed-view-model
convention `ComposedBookPage` established for Book Composition
(v0.70.0). `ReelTimeline` is an ordered tuple of these, plus the
cumulative `total_duration_ms` and any diagnostics.

## The `Reel` entity is thin; the timeline is computed, never authored

`Reel` (prefix `NUM-REEL`) requires exactly one content field:
`book: {id: ...}`. Nothing about per-scene duration, captions, or
which take is playing is ever written onto a `Reel` record -- all of
it is resolved fresh, on every compile, from the exact same graph
`CompileBooksStage` already walks:

    Reel
      |  book: {id}  (+ formal HAS_REEL edge, Book -> Reel)
      v
    Book
      |  page_ids
      v
    BookPage --COMPOSES_SCENE--> Scene
             --USES_NARRATION--> Narration --MAY_HAVE_VOICE_LINE--> VoiceLine --HAS_VOICE_TAKE--> VoiceTake (published)
    Scene    --HAS_SCENE_ARTWORK--> SceneArtwork --USES_ARTWORK_TAKE--> ArtworkTake (published)

`resolve_reel()` (`numeria_forge/reel/resolver.py`) does not re-walk
this graph a second, independent way: it calls
`books.resolver.resolve_book()` directly for every page's
Scene/SceneArtwork/ArtworkTake/Narration resolution, then adds exactly
one thing `resolve_book()` has no reason to know about -- each page's
`Narration -> VoiceLine -> published VoiceTake` lookup, the same walk
`storyReelProfile.ts`'s `resolveReels()` already does client-side
(Narrated Reel, v0.73.0), now made canonical and server-side instead
of duplicated.

## Real durations, never guessed, with one real bug found and fixed

A frame's `duration_ms` is never a computed estimate: when a
narration's `VoiceLine` has a published `VoiceTake`, that take's own
`audio.duration_seconds` (computed once, at generation time, by
`numeria_forge.voice.pipeline` -- see v0.74.1's real WAV-duration fix,
which exists precisely because this number has to be trustworthy) is
read directly. Only a frame with no published narration voice take
falls back to `FALLBACK_FRAME_DURATION_MS` (4500ms), the exact same
constant `PlayMode.tsx`'s own `AUTOPLAY_INTERVAL_MS` uses for its
fixed-interval fallback -- so a Reel's canonical duration agrees with
what the browser would guess for the same silent frame, rather than
the two drifting apart.

While building `timeline.py` against the real Detective Derivative
Reel this session, every frame's `duration_ms` initially came out as
`0` instead of the real ~16 seconds each narration take actually
takes. The bug: `duration_seconds` lives nested inside a `VoiceTake`'s
own `audio:` block (alongside `path`/`format`/`sample_rate_hz`), not
at the entity's top level -- confirmed directly against a real
`VoiceTake` `entity.yaml` (`NUM-TAKE-000013`). `timeline.py` now reads
`voice_take.get("audio", {}).get("duration_seconds")`. Caught and
fixed via the same "run it for real, not just `ast.parse`" discipline
this whole session has used -- a mocked/fixture-only test would have
had no reason to catch a nested-vs-top-level field-path mistake like
this one.

## `numeria_forge.reel` package

Mirrors `numeria_forge.books`' own shape and division of labor
exactly:

- `models.py` -- `TimelineFrame`, `ReelTimeline`, `ReelCompositionError`,
  `FALLBACK_FRAME_DURATION_MS`.
- `resolver.py` -- `resolve_reel()`: ResolveReelStage +
  ValidateReelCompositionStage combined into one function (same
  "resolution and validation are the same walk" shape
  `books.resolver.resolve_book()` established). An ERROR diagnostic
  anywhere in the underlying Book always means the whole Reel cannot
  be compiled ("no orphan reels allowed"); a missing narration voice
  take is never an ERROR, since `MAY_HAVE_VOICE_LINE` is optional by
  design.
- `timeline.py` -- `build_timeline()`: turns a `ResolvedReel` into an
  immutable `ReelTimeline` with real per-frame durations and
  cumulative start times.
- `manifest.py` -- `build_manifest()`: `ReelTimeline` -> a plain dict
  ready for `json.dumps()`. No wall-clock timestamp field, so two
  compiles of the same unchanged Canon produce byte-identical JSON
  (Compiler Law #1).
- `renderer.py` -- `render_reel_html()`: a static, non-interactive
  HTML page listing every frame in order with its artwork, caption,
  and real timing. Deliberately not a second player -- Story
  Visualization's Play mode already owns the interactive experience
  and reads live Canon state over `/api/media/...`; this renderer's
  only job is proving the canonical timeline model round-trips into
  something real and viewable.
- `pipeline.py` -- `compile_reel()`: the one high-level entry point
  both `CompileReelsStage` and the `forge reel` CLI call. Writes
  `reel.html`, `manifest.json`, and copies each frame's artwork PNG
  and (when present) voice WAV into `assets/artwork/` and
  `assets/voice/` under `build/reels/<reel_id>/` -- binary output
  written directly to disk, the same "bypasses the text-only artifact
  queue" reasoning `CompileBooksStage` documents for its own PDF/PNG
  output.

## Compiler wiring

`CompileReelsStage` (`compiler/stages/compile_reels.py`) runs
immediately after `CompileBooksStage` in `FoundationCompiler`. It
iterates every `Reel` entity, calls `compile_reel()`, and extends
`context.diagnostics` with whatever `resolve_reel()` found. Verified
against the real repo Canon via a full `forge compile` run:
`entity_counts.Reel: 1`, `graph_statistics.edge_type_counts.HAS_REEL: 1`,
and stage metrics `reels_considered: 1, reels_compiled: 1,
reels_failed: 0` all appear correctly in the real compilation report.

## CLI

`forge reel compile <reel_id>` and `forge reel inspect <reel_id>`,
mirroring `forge book`'s shape. No separate `forge reel validate`:
unlike Book Composition's five *opt-in advisory* validators, a Reel
has nothing beyond what `resolve_reel()` already checks
build-blocking, so `inspect` surfacing the same diagnostics `compile`
would enforce is the whole story.

## Proof-of-concept content

`NUM-REEL-000001` (`knowledge/reels/`), pointing at Book 1 ("The
Adventures of Detective Derivative") via a `HAS_REEL` edge
(`NUM-REL-000695`). Compiled for real against the six real,
OpenAI-generated, published narration `VoiceTake`s already in the
Canon:

```
frame 1: Derivative Meets Delta       --   0.0s to  15.9s (voiced)
frame 2: The Silver Delta             --  15.9s to  32.3s (voiced)
frame 3: The Book of Change Awakens   --  32.3s to  49.5s (voiced)
frame 4: The First Clue of Change     --  49.5s to  66.7s (voiced)
frame 5: Measuring the Change         --  66.7s to  84.6s (voiced)
frame 6: The Pattern Appears          --  84.6s to 102.2s (voiced)
```

Total runtime 102.2s, all six frames timed from real audio, zero
fallback-timed frames.

## Verification

`ast.parse` clean across every new/changed file.

Real, end-to-end runs against the live Canon (not mocked): `forge
reel inspect`, `forge reel compile` (both standalone and via a full
`forge compile` run through the real `FoundationCompiler`), confirmed
correct manifest content, correct copied assets, and correct
integration into the real compilation report's stage metrics.

Two independent compiles of the same unchanged Canon produce
byte-identical `reel.html` and `manifest.json` (Compiler Law #1),
verified both via a direct file diff and via
`tests/reel/test_reel_pipeline.py::test_compile_reel_is_deterministic`.

`tests/reel/test_reel_pipeline.py` -- a real-data integration suite
(the same choice `numeria_forge.books` shipped with; v0.70.0 had no
dedicated pytest suite of its own either, verified against real
governed Canon content since its whole job is resolving *real*
published takes). Seven tests, all passing: real Book/page resolution,
real published-voice-take resolution, real non-fallback durations,
cumulative non-overlapping start times, real file output, determinism,
and an unknown-id error path. Run directly (not via `pytest`, which
was mid-lock from a concurrently running process on this session's
sandbox mount) by executing the test functions as plain Python against
the real repo Canon -- see the test file's own module docstring.
