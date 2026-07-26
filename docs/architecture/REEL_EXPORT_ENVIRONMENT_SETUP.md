# Reel Export: Real-World Environment Setup

## What this is

A runbook for the environment problems actually hit getting `forge
reel export` (v0.76.0) and `--ken-burns`/caption/title-card rendering
(v0.77.0) working on a real macOS development machine, after both
releases were already verified against real Canon data in the
sandbox this project is built in. None of what follows is
hypothetical -- every step here is what it actually took, in order,
on one real Mac, starting from a machine with no working `ffmpeg` on
`PATH` at all.

If `forge reel export` fails for a reason not covered here, that is
new information worth capturing back into this document -- it exists
specifically so the next setup (a teammate's machine, a CI runner, a
fresh install) does not have to rediscover any of this from scratch.

## Prerequisite: ffmpeg and ffprobe on PATH

`export_reel_mp4()` shells out to the real `ffmpeg`/`ffprobe`
binaries (see REEL_EXPORT_PIPELINE.md) -- there is no bundled or
vendored copy. `forge reel export` checks for both via `shutil.which`
before doing anything else and raises a clear `ReelExportError` if
either is missing, rather than failing deep inside a subprocess call.

    which ffmpeg
    which ffprobe

If either comes back empty, install ffmpeg -- see the drawtext note
below before reaching for a plain `brew install ffmpeg`, since the
plain formula's bottle is not guaranteed to include what
`--ken-burns`/captions/title cards actually need.

## `drawtext` requires a build with libfreetype

Any export that renders text on top of video -- burned-in captions
(on by default), Ken Burns (v0.77.0), and every title/credits card
(v0.77.0) -- uses ffmpeg's `drawtext` filter, which only exists in
builds compiled with `--enable-libfreetype`. A plain

    brew install ffmpeg

pulled a real, working `ffmpeg` binary on the machine this was tested
against, but its own `-version` output showed a configure line with
no `--enable-libfreetype` at all. The symptom is not a missing-binary
error -- ffmpeg runs, prints its normal version banner, and then
fails per-clip with:

    [AVFilterGraph @ ...] No such filter: 'drawtext'
    Error opening output file .../card-intro.mp4.
    Error opening output files: Filter not found

**Fix -- use the `ffmpeg-full` formula, no tap required** (this is
what actually worked):

    brew uninstall ffmpeg
    brew install ffmpeg-full
    which ffmpeg
    ffmpeg -filters | grep drawtext

`ffmpeg-full` installs its binary as `ffmpeg` on `PATH` (not under a
different name) and is a Homebrew Core formula -- no `brew tap`, no
third-party trust step. The last command should print a line starting
`... drawtext` once it is actually available; if it prints nothing,
`drawtext` still is not there and nothing downstream will work.

A third-party tap (`varenc/homebrew-ffmpeg`, `homebrew-ffmpeg/ffmpeg`)
was tried first and hit two more problems worth recording so they are
not re-debugged blind a second time:

- Recent Homebrew versions require explicitly trusting a third-party
  tap before any of its formulae can even be evaluated:

      Error: Refusing to load formula varenc/ffmpeg/ffmpeg from untrusted tap varenc/ffmpeg.

  Fixed with `brew trust varenc/ffmpeg` (or
  `brew trust --formula varenc/ffmpeg/ffmpeg` for just the one
  formula) -- see https://docs.brew.sh/Tap-Trust.
- After trusting it, the tap's own formula code raised a Ruby-level
  error (`wrong number of arguments (given 1, expected 0)`) -- a sign
  the tap itself was stale/incompatible with the installed Homebrew
  version, not something fixable from the CLI side. `ffmpeg-full`
  avoided this whole path entirely by not needing a tap at all.

If `ffmpeg-full` is ever unavailable for some reason, treat that stale-tap
failure as evidence to try a *different*, currently-maintained tap
rather than debugging the tap's Ruby code directly.

## macOS Gatekeeper can silently kill ffmpeg (exit -9)

Separately from the drawtext issue, a real run against this project's
own data failed with:

    Error: ffmpeg failed (exit -9):

Exit `-9` is `SIGKILL` -- ffmpeg was killed by the OS, not by
anything in `numeria_forge.reel.export`. On macOS this is Gatekeeper
quarantining a downloaded/unsigned binary and refusing to run it
non-interactively (no GUI prompt to click "Allow" through, since it's
launched from a `subprocess.run` call, not double-clicked in Finder).
If this happens again -- most likely with a manually-downloaded static
ffmpeg build rather than a Homebrew one -- clear the quarantine
attribute directly:

    xattr -d com.apple.quarantine $(which ffmpeg)
    xattr -d com.apple.quarantine $(which ffprobe)

A `no such attribute` response for either binary means that one was
already fine; the other is the one actually causing the kill. This
was not the eventual root cause on the machine this was debugged on
(that turned out to be missing `ffmpeg`/`drawtext` entirely, above),
but it is a real, previously-hit failure mode worth checking first if
`ffmpeg` is confirmed present and `drawtext`-capable and the process
still dies with no stderr output at all.

## Reinstall numeria-forge after pulling new CLI flags

Every `forge reel export` flag added in v0.77.0
(`--ken-burns`, `--caption-fade`, `--transition-type`, etc.) requires
a fresh `numeria-forge` install to actually appear -- this project's
own `pip install -e` (editable) resolution has a persistent,
unrelated bug (see earlier release notes), so the working install
method is non-editable and does not auto-update from a `git pull`:

    cd packages/numeria-forge
    pip uninstall numeria-forge -y
    pip install ".[openai]"

Symptom if this step is skipped: `forge reel export --ken-burns ...`
fails with `No such option: --ken-burns` (or the command/flag simply
does not exist yet) even though the source on disk already has it.

## Run from the foundation root, or pass --path

`forge reel compile`/`forge reel export`/`forge reel inspect` all
default to resolving Canon relative to the current working directory.
Running from `packages/numeria-forge` (a very natural place to be
right after reinstalling the package) produces
`no Reel found with id '...'`, not a missing-file error. Either `cd`
to the foundation root first, or pass
`--path /path/to/numeria-foundation` to any of the three commands.

## Full known-good sequence, start to finish

    cd packages/numeria-forge
    pip uninstall numeria-forge -y
    pip install ".[openai]"
    cd ..

    brew uninstall ffmpeg      # only if a plain `ffmpeg` was already installed
    brew install ffmpeg-full
    which ffmpeg
    ffmpeg -filters | grep drawtext   # must print a drawtext line

    cd /path/to/numeria-foundation
    forge reel compile NUM-REEL-000001
    forge reel export NUM-REEL-000001 --ken-burns --caption-fade 0.4 \
      --transition-type dissolve --intro-title "..." --credits "Story: ..."
