"""Rendering-option helpers for v0.77.0 ("Reel Polish"): Ken Burns
pan/zoom, caption fade-in/out, and safe-title text wrapping for
`reel.export`. Everything here is a pure function of its arguments --
no Canon access, no filesystem writes except where noted (caption/
title text files, which are plain temp scratch files the caller
owns) -- consistent with `export.py`'s own "never re-resolve the Book
graph" constraint.

Split out of `export.py` because these are optional presentation
concerns layered on top of the base exporter (v0.76.0), not the core
pipeline itself: `export_reel_mp4()` still works exactly as it did in
v0.76.0 with every `ExportConfig` polish field left at its default
(disabled).
"""

from __future__ import annotations

import textwrap
from pathlib import Path

# ---------------------------------------------------------------- paths


def escape_filter_path(path: Path) -> str:
    """Escape a filesystem path for safe use inside an ffmpeg filter
    option value. Filtergraph option values treat ':' as a key=value
    separator and '\\' as an escape character, both of which can
    appear in absolute paths (colon-bearing temp dirs, Windows drive
    letters). Defensive on the common case; avoids a repeat of the
    v0.76.0 caption-quoting bug, which was exactly this class of
    mistake applied to filter *text* instead of a filter *path*.
    """
    return str(path).replace("\\", "\\\\").replace(":", "\\:")


# ---------------------------------------------------------------- safe-title text wrapping

# Empirical average glyph width, as a fraction of font size, for the
# bundled DejaVu Sans Bold. Not exact per-character metrics (ffmpeg's
# drawtext does not expose a way to measure text width before
# rendering it), but close enough to keep captions and title cards
# inside a safe area across very different aspect ratios (a 1080x1920
# vertical export has roughly a third the width of a 1920x1080
# horizontal one for the same caption).
_AVG_GLYPH_WIDTH_FACTOR = 0.56
_MIN_CHARS_PER_LINE = 12


def wrap_text_for_safe_area(text: str, *, frame_width: int, fontsize: int, safe_margin: float) -> str:
    """Wrap `text` so it stays within a safe area inset from both
    edges by `safe_margin` (a fraction of `frame_width`, e.g. 0.08 for
    an 8% margin on each side -- matching broadcast safe-title
    convention). Returns the text with explicit newlines, ready to
    write straight to a drawtext `textfile`."""

    if not text:
        return text

    safe_width_px = max(frame_width * (1 - 2 * safe_margin), 1.0)
    avg_glyph_px = max(fontsize * _AVG_GLYPH_WIDTH_FACTOR, 1.0)
    max_chars = max(_MIN_CHARS_PER_LINE, int(safe_width_px / avg_glyph_px))
    return textwrap.fill(text, max_chars)


# ---------------------------------------------------------------- static (non-Ken-Burns) fit


def build_static_fit_filter(*, width: int, height: int) -> str:
    """The v0.76.0 letterbox behavior, unchanged: fit the source image
    entirely within width x height, padding with black bars rather
    than cropping. This stays the default (`ken_burns=False`) because
    it never loses any of the artwork -- Ken Burns trades some edge
    content for a fullscreen, no-bars fill plus motion."""
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black"
    )


# ---------------------------------------------------------------- Ken Burns (zoompan)

# 8 deterministic pan directions (dx, dy in {-1,0,1}), selected purely
# by `frame_number % 8` -- so a multi-frame Reel doesn't drift toward
# the same corner on every single frame, without introducing any
# randomness (Compiler Law #1 still applies: same manifest -> same
# frame_number -> same direction, every time).
_PAN_DIRECTIONS = ((0, 0), (1, 0), (1, 1), (0, 1), (-1, 0), (-1, -1), (0, -1), (-1, 1))
_PAN_STRENGTH = 0.12


def build_ken_burns_filter(
    *, frame_number: int, duration_s: float, width: int, height: int, fps: int, zoom_range: float
) -> tuple[str, int]:
    """Build a still-image Ken Burns (slow zoom-in + directional pan)
    filter chain for one frame, plus the exact output frame count the
    caller must pass to `-frames:v` (video-side timing has to be
    controlled by an explicit frame count here, not `-t`, per the
    zoompan mechanics note below).

    Returns `(filter_chain, total_frames)`.

    Implementation note -- this took two attempts to get right. The
    first attempt built the zoom by feeding a `crop` filter
    expressions that shrank over time using ffmpeg's `t` variable.
    That produced no error and a plausible-looking filter string, but
    real output frames pulled from the middle and end of the clip
    were pixel-identical (mean abs diff ~0.01/255) to the first frame:
    `crop`'s `w`/`h` expressions are evaluated once at filter init in
    this ffmpeg build, not per output frame, so the "shrinking crop
    window" never actually shrank. `zoompan` is the filter actually
    designed for this (its `zoom`/`x`/`y` expressions genuinely
    re-evaluate every output frame, referencing their own previous
    value via the `zoom` variable) -- verified for real against the
    same artwork (mean abs diff ~40/255 between first and last frame,
    a real, visible zoom).

    The source is first cover-cropped to the exact target aspect
    ratio (so a 256x256 artwork square doesn't distort or letterbox
    into a 1080x1920 vertical export), then upscaled 8x for zoom
    headroom, then zoompan'd back down to the target size with a
    zoom factor that increases linearly from 1.0 to `1+zoom_range`
    over the frame's own real duration (matching its manifest
    `duration_ms`, not a fixed constant -- a 4.5s fallback-timed frame
    and a 16.9s voiced frame each get one full, complete zoom cycle,
    never a stutter from restarting partway through).
    """

    total_frames = max(1, round(duration_s * fps))
    max_zoom = 1.0 + max(zoom_range, 0.0)
    increment = (max_zoom - 1.0) / total_frames

    pan_x_dir, pan_y_dir = _PAN_DIRECTIONS[frame_number % len(_PAN_DIRECTIONS)]

    zoom_expr = f"min(zoom+{increment:.8f},{max_zoom:.4f})"
    x_expr = f"iw/2-(iw/zoom/2)+(iw*{_PAN_STRENGTH:.3f})*{pan_x_dir}"
    y_expr = f"ih/2-(ih/zoom/2)+(ih*{_PAN_STRENGTH:.3f})*{pan_y_dir}"

    filters = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},"
        f"scale=iw*8:-1,"
        f"zoompan=z='{zoom_expr}':d={total_frames}:x='{x_expr}':y='{y_expr}':s={width}x{height}:fps={fps},"
        f"setsar=1"
    )
    return filters, total_frames


# ---------------------------------------------------------------- caption fade


def build_caption_filter(
    *,
    textfile_path: Path,
    font_path: Path,
    fontsize: int,
    duration_s: float,
    fade_s: float,
    width: int,
    height: int,
    safe_margin: float,
) -> str:
    """Build the drawtext filter fragment for a caption: bottom-anchored,
    inset from the bottom edge by `safe_margin` (of the shorter of
    width/height, so the inset reads consistently across very
    different aspect ratios), with an optional fade-in/fade-out.

    `fade_s` of 0 disables the fade (matches v0.76.0's always-on,
    non-fading caption exactly). A fade longer than half the frame's
    own duration is clamped to half -- a caption can fade in and back
    out again, but never spend zero time fully visible.
    """

    margin_px = int(round(min(width, height) * safe_margin))
    base = (
        f"drawtext=fontfile={escape_filter_path(font_path)}"
        f":textfile={escape_filter_path(textfile_path)}"
        f":fontcolor=white:fontsize={fontsize}"
        f":x=(w-text_w)/2:y=h-{margin_px}-text_h"
        ":box=1:boxcolor=black@0.55:boxborderw=12:line_spacing=6"
    )

    fade = max(fade_s, 0.0)
    if fade <= 0:
        return base

    effective_fade = min(fade, duration_s / 2)
    alpha_expr = (
        f"if(lt(t,{effective_fade:.3f}),t/{effective_fade:.3f},"
        f"if(gt(t,{duration_s:.3f}-{effective_fade:.3f}),"
        f"max(({duration_s:.3f}-t)/{effective_fade:.3f},0),1))"
    )
    return f"{base}:alpha='{alpha_expr}'"


# ---------------------------------------------------------------- title-card text


def build_title_card_filter(*, textfile_path: Path, font_path: Path, fontsize: int) -> str:
    """Build the drawtext filter fragment for a centered, static title
    card (intro/outro/credits) -- vertically and horizontally centered,
    multi-line text (drawtext measures `text_h` across all lines when
    the textfile contains embedded newlines, so a single `y` expression
    centers the whole block)."""

    return (
        f"drawtext=fontfile={escape_filter_path(font_path)}"
        f":textfile={escape_filter_path(textfile_path)}"
        f":fontcolor=white:fontsize={fontsize}"
        ":x=(w-text_w)/2:y=(h-text_h)/2:line_spacing=10"
    )
