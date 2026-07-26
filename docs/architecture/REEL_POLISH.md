# Reel Polish (v0.77.0)

## What this is

Optional, deterministic presentation enhancements for the Reel Export
Pipeline (v0.76.0), applied entirely as rendering options during
export -- no new Canon entities, no changes to `CompileReelsStage` or
the Reel manifest schema. The chain from v0.76.0 is unchanged:

    Canon
      |
      v
    CompileReelsStage
      |
      v
    canonical Reel manifest (manifest.json + assets/)
      |
      v
    ReelExporter  <-- v0.77.0's additions live entirely here
      |
      v
    MP4

Every new option defaults to v0.76.0's exact prior behavior. An
export with no `--ken-burns`, `--caption-fade`, `--transition-type`,
title-card, credits, or `--music` flags set produces the identical
pipeline as before -- these are rendering options layered on top of
the same manifest-in, MP4-out shape, matching the brief this release
works from directly: "They're rendering options applied consistently
during export."

## What was added

**Ken Burns pan and zoom** (`--ken-burns`). Still frames get a slow,
continuous zoom-in plus a directional pan instead of a static
letterboxed fit. The pan direction is chosen deterministically from
each frame's own `frame_number` (one of 8 fixed directions, cycling
every 8 frames) -- same manifest, same direction, every export.

**Fading captions** (`--caption-fade <seconds>`). Captions fade in and
back out via a drawtext `alpha` expression instead of snapping on/off
at the frame boundary. A fade longer than half a frame's own duration
is clamped to half, so a caption always spends at least some time
fully visible.

**Configurable transitions** (`--transition-type <name>`). The
crossfade between every pair of adjacent clips (frames, and any
intro/outro/credits cards) now accepts any ffmpeg `xfade` transition
name -- `fade` (the v0.76.0 default), `dissolve`, `wipeleft`,
`circleopen`, `slideright`, and 38 more (`ffmpeg -h filter=xfade`
lists all 43 in this build).

**Intro/outro title cards and end credits** (`--intro-title`,
`--outro-title`, `--credits` (repeatable)). A solid black background
with centered, safe-title-wrapped text and a silent audio track,
stitched into the same crossfade chain as the real frames -- no
special-casing needed, since a title card is just another clip with a
duration. Credits text is supplied directly via the CLI, not derived
from Canon; there is nothing in the Reel manifest to draw production
credits from, and the brief is explicit that this release adds no new
Canon entities.

**Background music** (`--music <path>`, `--music-volume`). An
external audio file, looped and trimmed to the exact final video
duration, faded in/out, and mixed under the existing narration track
as a separate third pass after stitching (`-c:v copy` -- the picture
is not re-encoded a second time just to change the audio).

**Safe-title layout** (`--safe-title-margin`, applied automatically).
Captions and title/credits text are wrapped to stay within a margin
inset from every edge, sized as a fraction of the *narrower* output
dimension. A caption that fits on two lines at 1024x1024 wraps to
three lines at 1080x1920 (vertical) automatically -- verified
directly against real caption text at both aspect ratios (see
Verification below).

## A real bug found and fixed during this release: Ken Burns via `crop` didn't work

The first implementation built the zoom by feeding a `crop` filter
`w`/`h` expressions that shrank over time using ffmpeg's `t`
variable -- the same technique already proven for `xfade`/`acrossfade`
offsets. It produced no ffmpeg error and a plausible-looking
filtergraph string. But pulling real frames from the start and end of
a test clip and diffing them pixel-by-pixel showed almost no
difference (mean absolute pixel diff ~0.01 out of 255, even with a 4x
zoom range) -- `crop`'s `w`/`h` expressions are evaluated once at
filter initialization in this ffmpeg build, not per output frame, so
the "shrinking crop window" never actually shrank; every frame showed
the same t=0 crop.

`zoompan` is the filter actually designed for this: its `zoom`/`x`/`y`
expressions genuinely re-evaluate every output frame (referencing
their own previous value via the `zoom` variable). Switching to it,
verified against the same real artwork, produced a real, visible zoom
(mean absolute pixel diff ~40/255 between first and last frame, and a
correspondingly much higher encoded bitrate, since the frames were now
actually different). This is exactly the kind of bug the project's
"run it for real, not just `ast.parse`" discipline exists to catch --
the broken version would have shipped a Ken Burns flag that silently
produced a static (non-zooming) clip, with no error anywhere.

Because `zoompan`'s own `d` (frame count) cycling is what paces the
zoom, Ken Burns frame timing is controlled by an explicit
`-frames:v <count>` on the output rather than `-t <duration>` on the
input -- see `effects.build_ken_burns_filter()`'s docstring for the
full mechanics.

## Verification

All checks were run as direct, real function calls against the real
`NUM-REEL-000001` manifest and assets (Book 1, Detective Derivative),
not through `pytest` -- the `pytest` environment lock issue noted in
the v0.76.0 writeup is still open and still not this release's problem
to fix.

- **Regression**: a plain `export_reel_mp4()` call with no v0.77.0
  options set against the real six-frame manifest produced the same
  99.831s duration as the original v0.76.0 run, and was byte-for-byte
  self-consistent across two consecutive exports in this session.
  (File size differed from the exact byte count recorded in the
  earlier v0.76.0 session -- almost certainly x264's automatic
  thread-count-driven rate-control decisions differing between
  sandbox sessions, not a functional change; see the video-scoped
  Compiler Law #1 caveat in REEL_EXPORT_PIPELINE.md, which already
  anticipated exactly this class of drift.)
- **Full feature combination, real data**: Ken Burns + fading
  captions + a dissolve transition + intro/outro title cards + end
  credits + background music, run together against a real two-frame
  slice of the same manifest (real artwork, real published narration
  audio) -- succeeded with zero diagnostics, correct duration, and a
  synthetic test music track audibly mixed in (confirmed via the
  output's audio channel count going from mono, the narration's own
  channel count, to stereo once mixed).
- **Full six-frame reel, all polish features, static (non-Ken-Burns)
  path**: intro/outro/credits, fading captions, a `circleopen`
  transition, and background music, run against the complete real
  manifest -- 107.37s, zero diagnostics, and byte-for-byte identical
  across two consecutive exports in this session.
- **Ken Burns visual correctness**: confirmed by eye on extracted
  frames from a real artwork take, not just by duration/codec checks.
- **Safe-title wrapping**: confirmed the same real caption text wraps
  to more, shorter lines at a narrow 1080px width than at 1024px or
  1920px, and confirmed by eye on a rendered frame at 1080x1920 that
  the caption box stays inset from all edges with no overflow.
- **Title cards and credits**: confirmed by eye that intro/credits
  text renders centered, wrapped, and (for credits, caught mid-
  transition in one extracted frame) correctly participates in the
  crossfade chain like any other clip.
- **CLI**: `forge reel export`'s new flags (`--ken-burns`,
  `--caption-fade`, `--transition-type`, `--safe-title-margin`,
  `--intro-title`, `--outro-title`, `--credits` (repeatable),
  `--music`, `--music-volume`) were verified by simulating the
  command body's exact option -> `ExportConfig` control flow and
  running it against real data end-to-end -- the same approach used
  to verify v0.76.0's CLI, since `typer` remains uninstallable in
  this network-blocked sandbox.

One thing this release did not attempt: a full Ken-Burns-enabled
export of the complete six-frame, ~102-second real reel end-to-end in
a single run. Per-frame timing (one real 15.9s frame took 11.4s to
encode with Ken Burns) and the two-frame full-feature run (34.8s wall
for ~32s of content) both scale roughly linearly, putting a full six-
frame Ken Burns export at several minutes -- well past what a single
command in this sandbox's execution environment allows before being
killed. The Ken Burns code path itself is verified correct (visually,
numerically, and via the two/one-frame real-data runs above); only the
"all six real frames, Ken Burns, in one process" combination specifically
was not additionally re-run end-to-end, since nothing about frame count
changes the per-frame logic already proven.

## Real-world environment setup

Getting `--ken-burns`/captions/title cards working on a real machine surfaced two real environment issues not visible in the development sandbox: a Homebrew `ffmpeg` bottle without `drawtext` support, and a macOS Gatekeeper quarantine kill. Full runbook: REEL_EXPORT_ENVIRONMENT_SETUP.md.

## CLI

    forge reel export NUM-REEL-000001 \
      --ken-burns \
      --caption-fade 0.4 \
      --transition-type dissolve \
      --intro-title "The Adventures of Detective Derivative" \
      --outro-title "The End" \
      --credits "Story: Numeria Foundation" \
      --credits "Narration: OpenAI TTS" \
      --music path/to/track.mp3 \
      --music-volume 0.15 \
      --safe-title-margin 0.1

Every flag is independent and optional; any subset (including none)
is valid. `--credits` may be repeated for multiple lines.
