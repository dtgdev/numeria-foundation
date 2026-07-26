"""`export_reel_mp4()` -- the ReelExporter link in v0.76.0's chain:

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

Two-pass approach, validated by hand against the real six-frame
NUM-REEL-000001 data before being written here as production code:

  Pass 1 (per frame): render one still-image + audio + caption clip
  per `TimelineFrame`, via `ffmpeg -loop 1 -i <artwork.png>` composited
  with either the frame's published voice take or a silent track (for
  fallback-timed frames with no narration), with the caption burned in
  via `drawtext=...:textfile=<caption.txt>` -- not inline `text=...`,
  because real caption text contains apostrophes that break ffmpeg's
  inline filtergraph quoting (see docs/architecture for the specific
  failure).

  Pass 2 (stitch): chain `xfade` (video) / `acrossfade` (audio)
  filters across all per-frame clips, each transition's offset
  computed from the running cumulative duration so clips overlap by
  exactly `config.transition_s` seconds rather than concatenating with
  a hard cut.

Determinism note (Compiler Law #1, video-scoped): encoding is run
with `-fflags +bitexact -flags:v +bitexact -flags:a +bitexact
-map_metadata -1` and a fixed preset/crf/font, so two exports of the
same unchanged manifest on the same ffmpeg/libx264 build produce
byte-identical output. That "same ffmpeg build" caveat is real and
new for this release -- video encoders are not guaranteed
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
DEFAULT_CAPTION_FONTSIZE = 28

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
    transition_s: float = DEFAULT_TRANSITION_S
    font_path: Path = _BUNDLED_FONT
    caption_fontsize: int = DEFAULT_CAPTION_FONTSIZE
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
    reads only `manifest` and files under `assets_root`, writes only
    to a private temp directory and `output_path`. Raises
    `ReelExportError` on any failure; never returns a "partial"
    result."""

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

    diagnostics: list[Diagnostic] = []

    with tempfile.TemporaryDirectory(prefix="numeria-reel-export-") as tmp:
        tmp_dir = Path(tmp)
        clip_paths: list[Path] = []
        durations_s: list[float] = []

        for index, frame in enumerate(frames):
            clip_path, duration_s = _render_frame_clip(
                frame, index=index, assets_root=assets_root, tmp_dir=tmp_dir, config=cfg
            )
            clip_paths.append(clip_path)
            durations_s.append(duration_s)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        expected_duration_s = _stitch_clips(
            clip_paths, durations_s, output_path=output_path, config=cfg, diagnostics=diagnostics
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


def _render_frame_clip(
    frame: dict, *, index: int, assets_root: Path, tmp_dir: Path, config: ExportConfig
) -> tuple[Path, float]:
    artwork_path = assets_root / frame["artwork_asset"]
    if not artwork_path.is_file():
        raise ReelExportError(f"missing artwork asset for frame {index + 1}: {artwork_path}")

    duration_s = max(float(frame["duration_ms"]) / 1000.0, 0.001)

    voice_asset = frame.get("voice_asset")
    voice_path = (assets_root / voice_asset) if voice_asset else None
    if voice_path is not None and not voice_path.is_file():
        raise ReelExportError(f"missing voice asset for frame {index + 1}: {voice_path}")

    filters = (
        f"scale={config.width}:{config.height}:force_original_aspect_ratio=decrease,"
        f"pad={config.width}:{config.height}:(ow-iw)/2:(oh-ih)/2:color=black"
    )

    caption_text = (frame.get("caption_text") or "").strip()
    if caption_text:
        caption_txt_path = tmp_dir / f"caption-{index:03d}.txt"
        caption_txt_path.write_text(caption_text, encoding="utf-8")
        filters += (
            f",drawtext=fontfile={_escape_filter_path(config.font_path)}"
            f":textfile={_escape_filter_path(caption_txt_path)}"
            f":fontcolor=white:fontsize={config.caption_fontsize}"
            ":x=(w-text_w)/2:y=h-140:box=1:boxcolor=black@0.55:boxborderw=12:line_spacing=6"
        )

    clip_path = tmp_dir / f"clip-{index:03d}.mp4"
    cmd = [
        config.ffmpeg_bin,
        "-y",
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

    cmd += [
        "-filter:v", filters,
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
        str(clip_path),
    ]
    _run_ffmpeg(cmd)
    return clip_path, duration_s


def _escape_filter_path(path: Path) -> str:
    # ffmpeg filtergraph option values treat ':' as a key=value
    # separator and '\\' as an escape character, both of which can
    # appear in absolute paths (e.g. on Windows, or a colon-bearing
    # temp dir). Escaping defensively here costs nothing on the
    # common case and avoids a repeat of the drawtext quoting bug this
    # release already hit once with inline `text=`.
    return str(path).replace("\\\\", "\\\\\\\\").replace(":", "\\\\:")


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
        requested_t = config.transition_s
        # A transition can never be longer than either clip it joins,
        # or the xfade offset goes negative and ffmpeg rejects the
        # filtergraph. Clip it and record why, rather than failing an
        # otherwise-valid export over one short frame.
        effective_t = min(requested_t, durations_s[i - 1] / 2, durations_s[i] / 2)
        if effective_t < requested_t:
            diagnostics.append(
                Diagnostic(
                    code="reel-export.transition-shortened",
                    severity=Severity.WARNING,
                    message=(
                        f"transition {i} shortened from {requested_t:.3f}s to "
                        f"{effective_t:.3f}s -- an adjacent frame was too short "
                        "for the configured crossfade duration"
                    ),
                )
            )
        offset = cumulative - effective_t
        v_label, a_label = f"v{i}", f"a{i}"
        filter_parts.append(
            f"[{prev_v}][{i}:v]xfade=transition=fade:duration={effective_t:.3f}:"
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
