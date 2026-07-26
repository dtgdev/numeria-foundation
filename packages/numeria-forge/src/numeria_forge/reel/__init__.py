"""Reel Composition Pipeline (v0.75.0) -- a canonical, compiled
timeline model for a Book's narrated playback:

    Book -> Reel -> Scene Timing -> Caption Timeline -> Voice Timeline
    -> Artwork Timeline -> Manifest

See `models.py` for why that chain becomes one `TimelineFrame` per
scene rather than four parallel arrays, and
`docs/architecture/REEL_COMPOSITION_PIPELINE.md` for the full release
writeup.
"""

from __future__ import annotations

from numeria_forge.reel.models import (
    FALLBACK_FRAME_DURATION_MS,
    ReelCompositionError,
    ReelTimeline,
    TimelineFrame,
)
from numeria_forge.reel.pipeline import ReelCompilationResult, compile_reel
from numeria_forge.reel.resolver import ResolvedReel, ResolvedReelPage, resolve_reel
from numeria_forge.reel.timeline import build_timeline

__all__ = [
    "FALLBACK_FRAME_DURATION_MS",
    "ReelCompilationResult",
    "ReelCompositionError",
    "ReelTimeline",
    "ResolvedReel",
    "ResolvedReelPage",
    "TimelineFrame",
    "build_timeline",
    "compile_reel",
    "resolve_reel",
]
