# Reel Export Pipeline (v0.76.0)

> v0.77.0 ("Reel Polish") added optional rendering enhancements on top of this same exporter -- Ken Burns pan/zoom, fading captions, configurable transitions, intro/outro/credits cards, background music, and safe-title text wrapping. See REEL_POLISH.md; nothing in this document changed as a result -- v0.77.0 added new `ExportConfig` fields, all defaulting to the exact behavior described below.

## What this is

The MP4 exporter for the Reel Composition Pipeline (v0.75.0). Where
v0.75.0 produced a canonical, deterministic *timeline* -- `manifest.json`
and `reel.html`, both plain text -- v0.76.0 adds `ReelExporter`, which
compiles that same manifest into a real, publishable video file:

    Canon
      |
      v
    CompileReelsStage
      |
      v
    canonical Reel manifest (manifest.json + assets/)
      |
      v
    ReelExporter
      |
      v
    MP4

Deliberately narrow, per the brief this release works from: still-image
frames (no camera motion), narration audio, burned-in caption overlays,
and a fade/crossfade transition between frames -- no skeletal or
generative character animation. That is explicitly out of scope for
this release and left for a later Storyboard Composition pipeline
(camera, motion, transitions as first-class Canon concepts) to build
on top of this exporter rather than around it.

## The hard constraint: the exporter never re-resolves the Book graph

`numeria_forge.reel.export` imports nothing from `numeria_forge.knowledge`
and nothing from `numeria_forge.domain`. `export_reel_mp4()` is a pure
function of `(manifest: dict, assets_root: Path, output_path: Path,
config: ExportConfig)` -- its only inputs are the already-written
`manifest.json` (the exact dict `reel.pipeline.compile_reel()` wrote to
disk, or an equivalent one held in memory) and the `assets/` directory
sitting next to it. It has no way to look up a Book, Scene, VoiceTake,
or ArtworkTake, and no `KnowledgeQuery` ever reaches it.

That is a design choice, not an accident: the manifest is already the
single source of truth for "what plays when," built once by
`CompileReelsStage`/`compile_reel()`. If the exporter could also derive
timing from Canon, there would be two independent code paths capable of
disagreeing about a Reel's frames -- exactly the kind of drift the
Reel entity was introduced to eliminate in the first place. `forge reel
export` therefore requires `forge reel compile` to have already run;
it reads only what that command wrote.

## Two-pass ffmpeg pipeline

There is no suitable pure-Python video library available in this
environment (no `moviepy`/`imageio_ffmpeg`, and package installs are
network-blocked here), so the exporter shells out to the `ffmpeg` /
`ffprobe` binaries directly via `subprocess`. Two passes:

**Pass 1 -- per-frame clip.** For each `TimelineFrame` in the manifest,
render one small MP4: the frame's artwork PNG looped for its real
`duration_ms`, composited with either its published `VoiceTake` WAV or
(for a fallback-timed frame with no narration) a silent `anullsrc`
track of the same duration, letterboxed to the configured output
dimensions (`scale=...:force_original_aspect_ratio=decrease,pad=...`),
with the caption burned in via ffmpeg's `drawtext` filter.

Caption text is written to a small `.txt` file per frame and referenced
via `drawtext=...:textfile=<path>` rather than passed inline as
`text='...'`. That is a fix for a real bug found while prototyping
against actual caption content: several of Book 1's real captions
contain apostrophes (`'Look again -- slower this time.'`), and
ffmpeg's inline filtergraph value parser cannot reliably distinguish an
apostrophe inside quoted text from the quote's own delimiter, even when
escaped. Reading the caption from a file sidesteps filtergraph-level
escaping for arbitrary text entirely -- colons, quotes, and commas all
stop being special.

**Pass 2 -- crossfade stitch.** The per-frame clips are joined with a
chained `xfade` (video) / `acrossfade` (audio) filter pair per
transition, rather than a hard-cut concatenation. Each transition
overlaps the previous frame and the next by `config.transition_s`
seconds (default 0.5s); the filtergraph's `offset` for transition *i*
is the running cumulative duration of the merged stream so far, minus
the transition length -- and that cumulative duration itself shrinks
by the transition length after each step, since a crossfade is an
overlap, not an addition. If any two adjacent frames are shorter than
twice the configured transition, the transition is automatically
shortened to fit (never allowed to exceed half of either neighboring
frame) and a `WARNING`-severity diagnostic is recorded explaining why
-- this keeps an unusual but valid Reel (e.g. one with several very
short fallback-timed frames) exportable instead of failing outright.

Both passes encode with `-fflags +bitexact -flags:v +bitexact -flags:a
+bitexact -map_metadata -1` and a fixed `-preset`/`-crf`, so two
exports of the same unchanged manifest on the same machine produce
byte-identical output -- verified directly: two real exports of
`NUM-REEL-000001`, several minutes apart, produced files with an
identical SHA/byte-for-byte match (`cmp` reported no difference).

## Compiler Law #1, video-scoped

The existing Compiler Law #1 ("Same Canon + Same Compiler Version =
Identical Output") holds for the HTML/JSON/PDF artifacts every other
stage produces, on any machine, because those are pure-Python text
generation. Video encoding is different: `-fflags +bitexact` and a
fixed encoder configuration guarantee determinism *for a given
ffmpeg/libx264 build*, but there is no guarantee across different
ffmpeg builds or platforms (the encoder's internal implementation is
free to change between versions even when the CLI flags are identical).
Two exports on the same machine will match byte-for-byte; a colleague
exporting the same Reel on a different ffmpeg build should expect the
same frames, timing, and near-identical file size, but not necessarily
an identical file. This is called out explicitly rather than left
implicit, since it is a real, new caveat this release introduces that
did not exist for any prior compiler stage.

## The font

Captions are rendered with a bundled copy of DejaVu Sans Bold
(`packages/numeria-forge/src/numeria_forge/reel/assets/fonts/`) rather
than a font looked up via host fontconfig. This package is developed
in a Linux sandbox but run on the maintainer's Mac; fontconfig search
paths differ across machines (and may not resolve at all on some), and
a silently-substituted fallback font would break the same byte-for-byte
determinism guarantee the rest of the compiler relies on. DejaVu Sans
is distributed under the Bitstream Vera License, which permits exactly
this kind of redistribution provided the copyright/trademark notice
travels with the font -- see the accompanying `LICENSE.txt` in the same
directory.

## What a first exporter needs (and does)

- Still-image frames: yes, one per `TimelineFrame`, letterboxed to a
  configurable fixed output size (default 1024x1024).
- Narration tracks: yes, the frame's published `VoiceTake` audio, or
  silence for a fallback-timed frame.
- Caption overlays: yes, burned in via `drawtext`/`textfile`.
- Fade or crossfade transitions: yes, `xfade`/`acrossfade`, default
  0.5s, configurable, auto-shortened (with a diagnostic) when a frame
  is too short for the configured length.
- Fixed output dimensions: yes, configurable via `ExportConfig`
  (default 1024x1024).
- Deterministic encoding configuration: yes -- fixed preset/crf/codec,
  `bitexact` flags, no embedded metadata, bundled font.
- Duration and integrity validation: yes -- after export, `ffprobe` is
  used to confirm exactly one video and one audio stream (`h264`/`aac`
  by default), and the container's reported duration is checked against
  the expected post-crossfade duration within a small tolerance. A
  file that fails either check is deleted rather than left on disk as
  a broken artifact, and `ReelExportError` is raised.
- Publishable MP4 artifact: yes -- `-movflags +faststart` so the file
  is streamable/web-playable immediately, not just downloadable.

## What it deliberately does not do

- No camera motion, no pan/zoom (Ken Burns or otherwise) on the still
  frames.
- No skeletal or generative character animation.
- No music or sound-effect layer beyond narration.
- No storyboard-level shot composition (multiple camera angles per
  scene). All of the above are explicitly reserved for a later
  Storyboard Composition pipeline that can build on this exporter's
  manifest-in, MP4-out shape rather than replacing it.

## Why export is a CLI action, not a compiler stage

Unlike every other `FoundationCompiler` stage (all of which run in
well under a second against the real Canon), a six-frame video export
took approximately 26 seconds end-to-end in this environment, and both
frame count and configured resolution/fps scale that cost directly.
Running it automatically on every `forge compile` would make the
compiler's normal, fast feedback loop (Canon edit -> recompile ->
inspect) noticeably slower for a step most edits do not need. `forge
reel export` is therefore an explicit, opt-in CLI action -- run after
`forge reel compile`, on the manifest it already wrote -- rather than
a stage wired into `FoundationCompiler.compile()`. A future release
could add an opt-in `--export-video` flag mirroring the existing
`incremental`/`parallel`/`cache`/`profile` flag pattern if automatic
export becomes desirable; nothing about `export_reel_mp4()`'s design
prevents that, since it is already a pure function a stage could call.

## CLI

    forge reel compile NUM-REEL-000001
    forge reel export NUM-REEL-000001

`export` reads `<reels-root>/<reel_id>/manifest.json` (the same output
directory `compile` wrote to; override with `--reels-root` if `compile`
used a non-default `--output`) and writes
`<reels-root>/<reel_id>/<reel_id>.mp4` by default (override with
`--output`). Encoding can be tuned per-invocation: `--width`, `--height`,
`--fps`, `--crf`, `--transition`. `--json` emits a structured result
instead of the human-readable summary. Requires `ffmpeg`/`ffprobe` on
`PATH` (`brew install ffmpeg` on macOS); a clear `ReelExportError` is
raised if they are missing, rather than a confusing subprocess failure
downstream.

## Real-data verification

Run against the real six-frame `NUM-REEL-000001` (Book 1, Detective
Derivative's origin story) manifest produced by `forge reel compile`:

- Export succeeded: 6 frames, 99.831s duration, ~2.42MB, `h264`/`aac`,
  1024x1024 @ 30fps, zero diagnostics (no frame required a shortened
  transition).
- Two independent exports of the same manifest, run several minutes
  apart, produced byte-for-byte identical output files (`cmp` reported
  no difference) -- direct evidence for the Compiler Law #1 caveat
  above, on this machine's ffmpeg build.
- Single-frame edge case (exercises the no-crossfade-needed code path)
  exported correctly: 15.9s, matching the one frame's own duration
  exactly.
- Error paths verified directly: an empty-frames manifest, a manifest
  referencing a missing asset file, and a missing `ffmpeg` binary each
  raised a clear `ReelExportError` rather than a raw subprocess
  traceback or a corrupt partial file.
- `--width`/`--height`/`--transition` overrides verified to actually
  change the encoded output (confirmed via `ffprobe` on the resulting
  file) and to change total duration by exactly the arithmetic the
  crossfade-offset design predicts (a smaller transition duration
  yields a longer total, since less time is spent overlapping).

As with v0.75.0, the `pytest` environment lock issue (site-packages
reads hanging with `OSError: [Errno 35] Resource deadlock avoided` on
this shared mount) meant these checks were run as direct, real
function calls against the real manifest and real assets rather than
through `pytest` -- the same precedent already established, and one
this release's own brief explicitly said should not diminish it.


## Real-world environment setup

See REEL_EXPORT_ENVIRONMENT_SETUP.md for the exact steps this took on a real macOS machine, including the drawtext/libfreetype and Gatekeeper issues.
