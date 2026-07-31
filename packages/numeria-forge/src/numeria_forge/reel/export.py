"""`export_reel_mp4()` -- the ReelExporter link in the chain:

    Canon -> CompileReelsStage -> canonical Reel manifest -> ReelExporter -> MP4

This module is deliberately isolated from the rest of `numeria_forge`:
it imports nothing from `numeria_forge.knowledge`, nothing from
`numeria_forge.domain`, and nothing that could re-resolve the Book
graph. Its only inputs are the already-written `manifest.json` (as a
plain dict) that `reel.pipeline.compile_reel()` produced, the
`assets/` directory next to it, and an `ExportConfig`. That is the
hard constraint the v0.76.0 brief states directly: "The exporter
should never re-resolve the Book graph." Re-deriving anything from
Canon here would violate that -- and would also mean two different
code paths could disagree about what a Reel's frames are.

v0.76.0 shipped the base exporter: still-image frames, narration
audio, burned-in captions, a fixed crossfade transition, deterministic
encoding, and post-export duration/integrity validation.

v0.77.0 ("Reel Polish") adds optional, deterministic presentation
enhancements on top of that same manifest-in/MP4-out shape -- Ken
Burns pan/zoom, fading captions, configurable transition types,
intro/outro title cards, end credits, an optional background music
bed, and safe-title text wrapping for non-square aspect ratios. Every
new `ExportConfig` field defaults to v0.76.0's exact prior behavior
(disabled/off), so an export with no new options set is byte-for-byte
the same pipeline as before -- these are rendering options, not new
pipeline stages, matching the brief: "They're rendering options
applied consistently during export," not new Canon entities.

Two-pass approach for the base frames, validated by hand against the
real six-frame NUM-REEL-000001 data before being written here as
production code (see `reel/effects.py` for the v0.77.0 additions and
docs/architecture/REEL_EXPORT_PIPELINE.md /
docs/architecture/REEL_POLISH.md for the full writeups):

  Pass 1 (per frame, plus intro/outro/credits cards): render one clip
  per element -- artwork+audio+caption for a real frame, or a solid
  background+centered text for a title/credits card.

  Pass 2 (stitch): chain `xfade` (video) / `acrossfade` (audio)
  filters across all clips in order, each transition's offset computed
  from the running cumulative duration.

  Pass 3 (optional): mix an external background music track under the
  stitched result's existing audio, video re-muxed with `-c:v copy`
  (no re-encoding the picture a second time).

Determinism note (Compiler Law #1, video-scoped): encoding is run
with `-fflags +bitexact -flags:v +bitexact -flags:a +bitexact
-map_metadata -1` and a fixed preset/crf/font, so two exports of the
same unchanged manifest and config on the same ffmpeg/libx264 build
produce byte-identical output. That "same ffmpeg build" caveat is
real and new as of v0.76.0 -- video encoders are not guaranteed
byte-identical across different libx264/libfdk builds the way our
pure-Python HTML/JSON compilers are, even with identical flags.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.reel import effects

# Bundled rather than looked up via host fontconfig: fontconfig paths
# differ across machines (this package is developed against a Linux
# sandbox but run on the maintainer's Mac), and a missing/substituted
# font would silently break Compiler Law #1 for video the same way an
# unpinned dependency would. Bitstream Vera License -- see the
# accompanying LICENSE.txt for the required attribution notice.
_BUNDLED_FONT = Path(__file__).parent / "assets" / "fonts" / "DejaVuSans-Bold.ttf"

DEFAULT_WIDTH = 1024
DEFAULT_HEIGHT = 1024
DEFAULT_FPS = 30
DEFAULT_CRF = 20
DEFAULT_PRESET = "medium"
DEFAULT_AUDIO_BITRATE = "128k"
DEFAULT_AUDIO_SAMPLE_RATE = 44100
DEFAULT_TRANSITION_S = 0.5
DEFAULT_TRANSITION_TYPE = "fade"
DEFAULT_CAPTION_FONTSIZE = 28
# Off by default: a caption with no fade is exactly v0.76.0's behavior.
DEFAULT_CAPTION_FADE_S = 0.0
DEFAULT_SAFE_TITLE_MARGIN = 0.08
DEFAULT_KEN_BURNS_ZOOM = 0.12
DEFAULT_TITLE_CARD_FONTSIZE = 40
DEFAULT_TITLE_CARD_S = 2.5
DEFAULT_CREDITS_FONTSIZE = 30
DEFAULT_CREDITS_S = 4.0
DEFAULT_MUSIC_VOLUME = 0.20
DEFAULT_MUSIC_FADE_S = 1.0

# Tolerance for the post-export duration check. Crossfade offsets are
# computed from the manifest's own millisecond durations, so drift
# should be sub-frame; this stays generous (whichever is larger)
# because ffmpeg's frame-boundary rounding compounds slightly with
# every additional transition in the chain.
_MIN_DURATION_TOLERANCE_S = 1.0
_DURATION_TOLERANCE_FRACTION = 0.03


class ReelExportError(Exception):
    """Raised for anything that prevents producing a valid, publishable
    MP4: a missing ffmpeg/ffprobe binary, a manifest with zero frames,
    a referenced asset file that is not actually on disk, an ffmpeg
    process that exits non-zero, or a finished file that fails the
    post-export duration/integrity check. Mirrors
    `ReelCompositionError`'s single-flat-exception-type convention --
    there is no partial/degraded export, only success or a clear
    reason it did not happen."""


@dataclass(frozen=True, slots=True)
class ExportConfig:
    width: int = DEFAULT_WIDTH
    height: int = DEFAULT_HEIGHT
    fps: int = DEFAULT_FPS
    crf: int = DEFAULT_CRF
    preset: str = DEFAULT_PRESET
    video_codec: str = "libx264"
    audio_codec: str = "aac"
    audio_bitrate: str = DEFAULT_AUDIO_BITRATE
    audio_sample_rate: int = DEFAULT_AUDIO_SAMPLE_RATE

    # Transitions between adjacent clips (frames, and any intro/outro/
    # credits cards). transition_type accepts any ffmpeg xfade
    # transition name (fade, wipeleft, circleopen, dissolve, ... 43
    # total in this ffmpeg build) -- "configurable transitions" (v0.77.0).
    transition_s: float = DEFAULT_TRANSITION_S
    transition_type: str = DEFAULT_TRANSITION_TYPE

    font_path: Path = _BUNDLED_FONT
    caption_fontsize: int = DEFAULT_CAPTION_FONTSIZE
    # Fade-in/fade-out captions (v0.77.0). 0 = always-on caption, the
    # exact v0.76.0 behavior.
    caption_fade_s: float = DEFAULT_CAPTION_FADE_S
    # Safe-title layout (v0.77.0): fraction of the shorter output
    # dimension kept clear of caption/title text on every edge, so
    # text stays legible across very different aspect ratios (a
    # 1080x1920 vertical export has far less width than a 1920x1080
    # horizontal one for the same caption).
    safe_title_margin: float = DEFAULT_SAFE_TITLE_MARGIN

    # Ken Burns pan/zoom (v0.77.0). Off by default -- the static
    # letterbox-fit frame is v0.76.0's exact prior behavior.
    ken_burns: bool = False
    ken_burns_zoom: float = DEFAULT_KEN_BURNS_ZOOM

    # Per-scene camera direction (v0.84.0 -- "Animation Studio
    # Foundation"). Keyed by a frame's manifest `frame_number`. A
    # frame with no entry here falls back to the global `ken_burns`/
    # `ken_burns_zoom` behavior above, unchanged -- these dicts default
    # empty, so no pre-v0.84.0 caller's output changes at all. A value
    # of "static" here always wins over `ken_burns=True` for that one
    # frame (an explicit per-scene "hold still" the Inspector can set
    # even when the Reel's overall camera default is motion). Any
    # other value is one of `effects.CAMERA_MODES`.
    frame_camera: dict[int, str] = field(default_factory=dict)
    frame_camera_zoom: dict[int, float] = field(default_factory=dict)

    # Per-join transition override (v0.84.0), keyed by the 1-based
    # join index `_stitch_clips` already iterates over internally
    # (i.e. the join before the i-th clip in final render order,
    # counting any intro title card as clip 0). Building the
    # frame-number -> join-index translation is `animation.resolver`'s
    # job, not this module's -- `export.py` stays a mechanical
    # consumer of whatever join indices it's handed, the same
    # "exporter never re-derives Canon-shaped meaning" rule the module
    # docstring states for frames themselves. Empty by default -- an
    # export with no overrides uses `transition_s`/`transition_type`
    # for every join, unchanged.
    transition_overrides: dict[int, tuple[str, float]] = field(default_factory=dict)

    # Caption position (v0.84.0): "bottom" (v0.76.0's exact original
    # behavior, kept byte-identical for back-compat), "top", "middle",
    # "bottom-safe" (v1.22.0 -- same anchor as "bottom" but wrapped
    # with `effects.wrap_caption_safe()`'s 2-line/narrower-width cap,
    # the new code-level default for any Direction that never set an
    # explicit position), "auto" (v1.22.0 -- resolved per-frame by
    # `animation.resolver` from each frame's real CompositionBible
    # `text_safe_area`, landing in `frame_caption_position` below;
    # this literal string should never reach `effects.
    # build_caption_filter()` itself), or "hidden" (suppresses the
    # caption for every frame regardless of `caption_text`).
    caption_position: str = "bottom-safe"

    # Per-frame caption position override (v1.22.0), keyed by manifest
    # `frame_number` -- mirrors `frame_camera`'s own shape and reason
    # for existing: "auto" mode needs a different real answer per
    # frame (each frame's own ArtworkTake may use a different
    # CompositionBible), so a single global `caption_position` string
    # can't carry it. Empty by default -- an export with no per-frame
    # resolution uses `caption_position` for every frame, unchanged.
    frame_caption_position: dict[int, str] = field(default_factory=dict)

    # Intro/outro title cards and end credits (v0.77.0). None/empty
    # disables each; no new Canon entities involved -- text is
    # supplied directly via config (CLI flags), not derived from Canon.
    title_card_fontsize: int = DEFAULT_TITLE_CARD_FONTSIZE
    intro_title: str | None = None
    intro_duration_s: float = DEFAULT_TITLE_CARD_S
    outro_title: str | None = None
    outro_duration_s: float = DEFAULT_TITLE_CARD_S
    credits_lines: tuple[str, ...] = ()
    credits_fontsize: int = DEFAULT_CREDITS_FONTSIZE
    credits_duration_s: float = DEFAULT_CREDITS_S

    # Optional background music bed (v0.77.0). None disables it --
    # narration-only audio, the exact v0.76.0 behavior.
    music_path: Path | None = None
    music_volume: float = DEFAULT_MUSIC_VOLUME
    music_fade_s: float = DEFAULT_MUSIC_FADE_S

    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"


@dataclass(frozen=True, slots=True)
class ReelExportResult:
    reel_id: str
    output_path: Path
    frame_count: int
    duration_seconds: float
    file_size_bytes: int
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)


def export_reel_mp4(
    manifest: dict,
    *,
    assets_root: Path,
    output_path: Path,
    config: ExportConfig | None = None,
) -> ReelExportResult:
    """Compile an already-built Reel manifest (the dict written by
    `reel.pipeline.compile_reel()` as `manifest.json`) into a
    publishable MP4 at `output_path`. Pure function of its arguments:
    reads only `manifest`, files under `assets_root`, and (if
    configured) `config.music_path`; writes only to a private temp
    directory and `output_path`. Raises `ReelExportError` on any
    failure; never returns a "partial" result."""

    cfg = config or ExportConfig()
    reel_id = manifest.get("reel_id", "<unknown>")
    frames = manifest.get("frames") or []
    if not frames:
        raise ReelExportError(f"reel '{reel_id}' has no frames to export")

    for binary in (cfg.ffmpeg_bin, cfg.ffprobe_bin):
        if shutil.which(binary) is None:
            raise ReelExportError(
                f"'{binary}' was not found on PATH -- install ffmpeg "
                "(e.g. `brew install ffmpeg` on macOS) before running "
                "`forge reel export`"
            )
    if not cfg.font_path.is_file():
        raise ReelExportError(f"bundled caption font not found: {cfg.font_path}")
    if cfg.music_path is not None and not cfg.music_path.is_file():
        raise ReelExportError(f"music track not found: {cfg.music_path}")

    diagnostics: list[Diagnostic] = []

    with tempfile.TemporaryDirectory(prefix="numeria-reel-export-") as tmp:
        tmp_dir = Path(tmp)
        clip_paths: list[Path] = []
        durations_s: list[float] = []

        if cfg.intro_title:
            clip_path, duration_s = _render_text_card_clip(
                cfg.intro_title,
                duration_s=cfg.intro_duration_s,
                fontsize=cfg.title_card_fontsize,
                tmp_dir=tmp_dir,
                label="intro",
                config=cfg,
            )
            clip_paths.append(clip_path)
            durations_s.append(duration_s)

        for index, frame in enumerate(frames):
            clip_path, duration_s = _render_frame_clip(
                frame, index=index, assets_root=assets_root, tmp_dir=tmp_dir, config=cfg
            )
            clip_paths.append(clip_path)
            durations_s.append(duration_s)

        if cfg.outro_title:
            clip_path, duration_s = _render_text_card_clip(
                cfg.outro_title,
                duration_s=cfg.outro_duration_s,
                fontsize=cfg.title_card_fontsize,
                tmp_dir=tmp_dir,
                label="outro",
                config=cfg,
            )
            clip_paths.append(clip_path)
            durations_s.append(duration_s)

        if cfg.credits_lines:
            credits_text = "\n".join(
                effects.wrap_text_for_safe_area(
                    line, frame_width=cfg.width, fontsize=cfg.credits_fontsize, safe_margin=cfg.safe_title_margin
                )
                for line in cfg.credits_lines
            )
            clip_path, duration_s = _render_text_card_clip(
                credits_text,
                duration_s=cfg.credits_duration_s,
                fontsize=cfg.credits_fontsize,
                tmp_dir=tmp_dir,
                label="credits",
                config=cfg,
                pre_wrapped=True,
            )
            clip_paths.append(clip_path)
            durations_s.append(duration_s)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        stitched_target = output_path if cfg.music_path is None else tmp_dir / "stitched.mp4"
        expected_duration_s = _stitch_clips(
            clip_paths, durations_s, output_path=stitched_target, config=cfg, diagnostics=diagnostics
        )

        if cfg.music_path is not None:
            _mix_background_music(
                stitched_target, output_path=output_path, duration_s=expected_duration_s, config=cfg
            )

    duration_s, size_bytes = _validate_output(
        output_path, expected_duration_s=expected_duration_s, config=cfg
    )

    return ReelExportResult(
        reel_id=reel_id,
        output_path=output_path,
        frame_count=len(frames),
        duration_seconds=duration_s,
        file_size_bytes=size_bytes,
        diagnostics=tuple(diagnostics),
    )


def _run_ffmpeg(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        tail = "\n".join(result.stderr.strip().splitlines()[-20:])
        raise ReelExportError(f"ffmpeg failed (exit {result.returncode}):\n{tail}")


def _encode_args(config: "ExportConfig") -> list[str]:
    """The shared, deterministic video+audio encode tail used by every
    clip-producing ffmpeg invocation (real frames, title cards, and
    credits) -- one place these flags live, so a change to the
    determinism/bitexact configuration can't drift between them."""
    return [
        "-c:v", config.video_codec,
        "-pix_fmt", "yuv420p",
        "-r", str(config.fps),
        "-preset", config.preset,
        "-crf", str(config.crf),
        "-c:a", config.audio_codec,
        "-b:a", config.audio_bitrate,
        "-ar", str(config.audio_sample_rate),
        "-shortest",
        "-fflags", "+bitexact",
        "-flags:v", "+bitexact",
        "-flags:a", "+bitexact",
        "-map_metadata", "-1",
    ]


def _resolve_caption_position(config: ExportConfig, frame_number: int) -> str:
    """The one place that turns `config.caption_position` (which may
    literally be the string `"auto"` -- a placeholder that must never
    reach `effects.build_caption_filter()`) plus this frame's own
    `frame_caption_position` override (v1.22.0, populated only by
    `animation.resolver` when the Direction's caption position really
    is `"auto"`, straight off this frame's real CompositionBible
    `text_safe_area`) into one concrete position string.

    - A real per-frame override always wins (it only exists because
      real per-frame composition data resolved one).
    - Otherwise, any non-"auto" global position is used as-is --
      "top"/"bottom"/"middle"/"hidden"/"bottom-safe" all pass through
      unchanged as far as *position* goes. (v1.22.1: this does NOT
      mean unchanged *wrap* behavior -- see the caller in
      `_render_frame_clip()`, which now applies the 2-line-cap safe
      wrap to every value except the literal "bottom", after a real
      Auto-resolved "top" caption on real narration text wrapped
      unbounded into 9+ lines and covered nearly the whole frame.)
    - "auto" with no per-frame override for this frame (e.g. this
      frame's take has no `composition_bible_id`, or its
      CompositionBible has no usable `text_safe_area`) falls back to
      "bottom-safe" -- still the safe-zone treatment, just without a
      composition-driven repositioning for this one frame.
    """

    override = config.frame_caption_position.get(frame_number)
    if override:
        return override
    if config.caption_position != "auto":
        return config.caption_position
    return "bottom-safe"


def _render_frame_clip(
    frame: dict, *, index: int, assets_root: Path, tmp_dir: Path, config: ExportConfig
) -> tuple[Path, float]:
    artwork_path = assets_root / frame["artwork_asset"]
    if not artwork_path.is_file():
        raise ReelExportError(f"missing artwork asset for frame {index + 1}: {artwork_path}")

    duration_s = max(float(frame["duration_ms"]) / 1000.0, 0.001)
    frame_number = int(frame.get("frame_number") or index + 1)

    voice_asset = frame.get("voice_asset")
    voice_path = (assets_root / voice_asset) if voice_asset else None
    if voice_path is not None and not voice_path.is_file():
        raise ReelExportError(f"missing voice asset for frame {index + 1}: {voice_path}")

    caption_filter = None
    caption_text = (frame.get("caption_text") or "").strip()
    # v1.22.0: resolved once per frame -- may differ from
    # `config.caption_position` itself ("auto" resolves to a concrete
    # value here; a real per-frame override can win even when the
    # global setting isn't "auto").
    effective_caption_position = _resolve_caption_position(config, frame_number)
    if caption_text and effective_caption_position != "hidden":
        # v1.22.1 -- real-content bug fix: a full narration-length
        # caption resolved to "top" (via real Auto-mode content, not
        # a hypothetical) wrapped with the old unbounded
        # wrap_text_for_safe_area() into 9+ lines, covering nearly
        # the entire frame -- exactly the "caption covers the whole
        # screen" failure this release was supposed to fix, just at
        # a different position. The safe-zone wrap (2-line cap,
        # narrower width) now applies to every *resolved* position
        # except the one literal legacy value ("bottom") that had
        # real pre-v1.22.0 authored content depending on its exact
        # unbounded wrap -- "top"/"middle"/"bottom-safe" (and
        # anything "auto" resolves to) all get the real cap, since
        # no real content ever authored "top"/"middle" before this
        # release for byte-identity to matter.
        if effective_caption_position == "bottom":
            wrapped = effects.wrap_text_for_safe_area(
                caption_text,
                frame_width=config.width,
                fontsize=config.caption_fontsize,
                safe_margin=config.safe_title_margin,
            )
        else:
            wrapped = effects.wrap_caption_safe(
                caption_text,
                frame_width=config.width,
                fontsize=config.caption_fontsize,
            )
        caption_txt_path = tmp_dir / f"caption-{index:03d}.txt"
        caption_txt_path.write_text(wrapped, encoding="utf-8")
        caption_filter = effects.build_caption_filter(
            textfile_path=caption_txt_path,
            font_path=config.font_path,
            fontsize=config.caption_fontsize,
            duration_s=duration_s,
            fade_s=config.caption_fade_s,
            width=config.width,
            height=config.height,
            safe_margin=config.safe_title_margin,
            position=effective_caption_position,
        )

    clip_path = tmp_dir / f"clip-{index:03d}.mp4"

    # v0.84.0: a per-scene `frame_camera` override wins over the
    # global `ken_burns` flag for this one frame. No entry for this
    # frame_number -> exactly the pre-v0.84.0 `if config.ken_burns`
    # branch, unchanged.
    camera_override = config.frame_camera.get(frame_number)
    use_ken_burns_path = config.ken_burns if camera_override is None else camera_override != "static"
    camera_mode = camera_override if camera_override not in (None, "static") else "zoom_in"
    zoom_range = config.frame_camera_zoom.get(frame_number, config.ken_burns_zoom)

    if use_ken_burns_path:
        video_filters, total_frames = effects.build_ken_burns_filter(
            frame_number=frame_number,
            duration_s=duration_s,
            width=config.width,
            height=config.height,
            fps=config.fps,
            zoom_range=zoom_range,
            camera_mode=camera_mode,
        )
        if caption_filter:
            video_filters += "," + caption_filter

        cmd = [config.ffmpeg_bin, "-y", "-loop", "1", "-i", str(artwork_path)]
        if voice_path is not None:
            cmd += ["-i", str(voice_path)]
        else:
            cmd += [
                "-f", "lavfi",
                "-t", f"{duration_s:.3f}",
                "-i", f"anullsrc=r={config.audio_sample_rate}:cl=stereo",
            ]
        # Ken Burns timing is controlled by an explicit output frame
        # count (-frames:v), not -t on the input, because zoompan's
        # own `d` cycling is what actually paces the zoom -- see
        # effects.build_ken_burns_filter's docstring for why the
        # naive `crop` + `t`-expression approach silently produced a
        # static (non-zooming) clip in this ffmpeg build.
        cmd += ["-filter:v", video_filters, "-frames:v", str(total_frames)]
        cmd += _encode_args(config)
        cmd += [str(clip_path)]
    else:
        video_filters = effects.build_static_fit_filter(width=config.width, height=config.height)
        if caption_filter:
            video_filters += "," + caption_filter

        cmd = [
            config.ffmpeg_bin, "-y",
            "-loop", "1",
            "-framerate", str(config.fps),
            "-t", f"{duration_s:.3f}",
            "-i", str(artwork_path),
        ]
        if voice_path is not None:
            cmd += ["-i", str(voice_path)]
        else:
            cmd += [
                "-f", "lavfi",
                "-t", f"{duration_s:.3f}",
                "-i", f"anullsrc=r={config.audio_sample_rate}:cl=stereo",
            ]
        cmd += ["-filter:v", video_filters]
        cmd += _encode_args(config)
        cmd += [str(clip_path)]

    _run_ffmpeg(cmd)
    return clip_path, duration_s


def _render_text_card_clip(
    text: str,
    *,
    duration_s: float,
    fontsize: int,
    tmp_dir: Path,
    label: str,
    config: ExportConfig,
    pre_wrapped: bool = False,
) -> tuple[Path, float]:
    """Render an intro/outro/credits card: a solid black background
    with centered text and a silent audio track, encoded the same
    deterministic way as a real frame clip so it can be stitched into
    the same crossfade chain without special-casing."""

    duration_s = max(duration_s, 0.001)
    wrapped = (
        text
        if pre_wrapped
        else effects.wrap_text_for_safe_area(
            text, frame_width=config.width, fontsize=fontsize, safe_margin=config.safe_title_margin
        )
    )
    txt_path = tmp_dir / f"card-{label}.txt"
    txt_path.write_text(wrapped, encoding="utf-8")

    video_filters = effects.build_title_card_filter(
        textfile_path=txt_path, font_path=config.font_path, fontsize=fontsize
    )

    clip_path = tmp_dir / f"card-{label}.mp4"
    cmd = [
        config.ffmpeg_bin, "-y",
        "-f", "lavfi", "-t", f"{duration_s:.3f}", "-i", f"color=c=black:s={config.width}x{config.height}:r={config.fps}",
        "-f", "lavfi", "-t", f"{duration_s:.3f}", "-i", f"anullsrc=r={config.audio_sample_rate}:cl=stereo",
        "-filter:v", video_filters,
    ]
    cmd += _encode_args(config)
    cmd += [str(clip_path)]
    _run_ffmpeg(cmd)
    return clip_path, duration_s


def _stitch_clips(
    clip_paths: list[Path],
    durations_s: list[float],
    *,
    output_path: Path,
    config: ExportConfig,
    diagnostics: list[Diagnostic],
) -> float:
    if len(clip_paths) == 1:
        cmd = [
            config.ffmpeg_bin, "-y",
            "-i", str(clip_paths[0]),
            "-c", "copy",
            "-map_metadata", "-1",
            "-movflags", "+faststart",
            str(output_path),
        ]
        _run_ffmpeg(cmd)
        return durations_s[0]

    inputs: list[str] = []
    for clip_path in clip_paths:
        inputs += ["-i", str(clip_path)]

    filter_parts: list[str] = []
    cumulative = durations_s[0]
    prev_v, prev_a = "0:v", "0:a"

    for i in range(1, len(clip_paths)):
        # v0.84.0: a per-join override wins over the global
        # transition_s/transition_type for this one join. No entry for
        # this join index -> exactly the pre-v0.84.0 defaults,
        # unchanged.
        override = config.transition_overrides.get(i)
        transition_type = override[0] if override else config.transition_type
        requested_t = override[1] if override else config.transition_s
        # A transition can never be longer than either clip it joins,
        # or the xfade offset goes negative and ffmpeg rejects the
        # filtergraph. Clip it and record why, rather than failing an
        # otherwise-valid export over one short frame or a short title
        # card.
        effective_t = min(requested_t, durations_s[i - 1] / 2, durations_s[i] / 2)
        if effective_t < requested_t:
            diagnostics.append(
                Diagnostic(
                    code="reel-export.transition-shortened",
                    severity=Severity.WARNING,
                    message=(
                        f"transition {i} shortened from {requested_t:.3f}s to "
                        f"{effective_t:.3f}s -- an adjacent clip was too short "
                        "for the configured crossfade duration"
                    ),
                )
            )
        offset = cumulative - effective_t
        v_label, a_label = f"v{i}", f"a{i}"
        filter_parts.append(
            f"[{prev_v}][{i}:v]xfade=transition={transition_type}:duration={effective_t:.3f}:"
            f"offset={offset:.3f}[{v_label}]"
        )
        filter_parts.append(f"[{prev_a}][{i}:a]acrossfade=d={effective_t:.3f}[{a_label}]")
        cumulative = cumulative + durations_s[i] - effective_t
        prev_v, prev_a = v_label, a_label

    cmd = [
        config.ffmpeg_bin, "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", f"[{prev_v}]",
        "-map", f"[{prev_a}]",
        "-c:v", config.video_codec,
        "-pix_fmt", "yuv420p",
        "-r", str(config.fps),
        "-preset", config.preset,
        "-crf", str(config.crf),
        "-c:a", config.audio_codec,
        "-b:a", config.audio_bitrate,
        "-ar", str(config.audio_sample_rate),
        "-fflags", "+bitexact",
        "-flags:v", "+bitexact",
        "-flags:a", "+bitexact",
        "-map_metadata", "-1",
        "-movflags", "+faststart",
        str(output_path),
    ]
    _run_ffmpeg(cmd)
    return cumulative


def _mix_background_music(
    stitched_path: Path, *, output_path: Path, duration_s: float, config: ExportConfig
) -> None:
    """Mix `config.music_path` under the already-stitched narration
    track. Runs as its own pass after stitching (rather than per-clip)
    so the music bed is one continuous, correctly-faded track across
    the whole Reel instead of N independently-faded fragments. Video
    is remuxed with `-c:v copy` -- the picture was already encoded
    once by `_stitch_clips`; there's no reason to spend a second
    lossy encode on it just to change the audio."""

    fade = max(config.music_fade_s, 0.0)
    fade_out_start = max(duration_s - fade, 0.0)

    music_chain = (
        f"[1:a]aloop=loop=-1:size=2000000000,atrim=0:{duration_s:.3f},"
        f"volume={config.music_volume:.4f}"
    )
    if fade > 0:
        music_chain += f",afade=t=in:d={fade:.3f},afade=t=out:st={fade_out_start:.3f}:d={fade:.3f}"
    music_chain += "[music]"

    filter_complex = f"{music_chain};[0:a][music]amix=inputs=2:duration=first:normalize=0[aout]"

    cmd = [
        config.ffmpeg_bin, "-y",
        "-i", str(stitched_path),
        "-i", str(config.music_path),
        "-filter_complex", filter_complex,
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", config.audio_codec,
        "-b:a", config.audio_bitrate,
        "-ar", str(config.audio_sample_rate),
        "-fflags", "+bitexact",
        "-flags:a", "+bitexact",
        "-map_metadata", "-1",
        "-movflags", "+faststart",
        str(output_path),
    ]
    _run_ffmpeg(cmd)


def _validate_output(
    output_path: Path, *, expected_duration_s: float, config: ExportConfig
) -> tuple[float, int]:
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise ReelExportError(f"export produced no output file at {output_path}")

    cmd = [
        config.ffprobe_bin,
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        output_path.unlink(missing_ok=True)
        raise ReelExportError(f"ffprobe could not read exported file: {result.stderr.strip()}")

    probe = json.loads(result.stdout)
    streams = probe.get("streams", [])
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    if len(video_streams) != 1 or len(audio_streams) != 1:
        output_path.unlink(missing_ok=True)
        raise ReelExportError(
            f"exported file has {len(video_streams)} video and "
            f"{len(audio_streams)} audio stream(s), expected exactly one of each"
        )

    duration_s = float(probe.get("format", {}).get("duration", 0.0))
    tolerance = max(_MIN_DURATION_TOLERANCE_S, expected_duration_s * _DURATION_TOLERANCE_FRACTION)
    if abs(duration_s - expected_duration_s) > tolerance:
        output_path.unlink(missing_ok=True)
        raise ReelExportError(
            f"exported duration {duration_s:.3f}s deviates from expected "
            f"{expected_duration_s:.3f}s by more than tolerance {tolerance:.3f}s"
        )

    return duration_s, output_path.stat().st_size
