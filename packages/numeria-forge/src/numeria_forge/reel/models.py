"""View models for the Reel Composition Pipeline (v0.75.0).

Mirrors `numeria_forge.books.models`' own shape and rationale exactly:
`TimelineFrame` is the one place resolved values are allowed to live
-- generated output, produced fresh on every compile from live Canon
data, never itself a Canon entity. The source `Reel` entity stays
reference-only forever (just a `book: {id: ...}` pointer); this
module is where resolution results land.

The brief this release works from described the timeline as a chain:

    Book -> Reel -> Scene Timing -> Caption Timeline -> Voice Timeline
    -> Artwork Timeline -> Manifest

That chain names what a frame's fields ARE (a scene's timing, its
caption, its voice reference, its artwork reference), not four
separate parallel data structures to keep in lockstep. `TimelineFrame`
is deliberately ONE resolved view model per frame -- the same
single-composed-view-model convention `ComposedBookPage` established
for Book Composition (v0.70.0) -- rather than four arrays that could
drift out of index-alignment with each other. `manifest.py` is where
the chain's last link (Manifest) actually lands: a
`ReelTimeline` serialized to JSON.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic

# Fallback pacing for a frame with no published narration voice take
# to derive real timing from -- matches
# `apps/studio/frontend/src/studios/StoryReel/PlayMode.tsx`'s own
# `AUTOPLAY_INTERVAL_MS` exactly, so a Reel's canonical, compiled
# duration always agrees with what Play mode already guesses live in
# the browser for the same silent frame, rather than the two
# independently drifting.
FALLBACK_FRAME_DURATION_MS = 4500


class ReelCompositionError(Exception):
    """Raised for a precondition failure that prevents even attempting
    resolution: an unknown Reel id, a Reel whose `book` pointer does
    not resolve, or a Book with no `page_ids` at all. Distinct from a
    `Diagnostic` (which represents "this reel was inspected and found
    to have a problem") -- this is "this reel could not be inspected
    in the first place." Mirrors `BookCompositionError`'s own
    single-flat-exception-type convention."""


@dataclass(frozen=True, slots=True)
class TimelineFrame:
    """One BookPage/Scene's fully-resolved position in the reel's
    timeline -- everything the HTML renderer and manifest writer need,
    with nothing left to look up. Built by `timeline.build_timeline()`
    from a `resolver.ResolvedReel` result."""

    frame_number: int
    start_ms: int
    duration_ms: int
    duration_source: str  # "voice" | "fallback"

    page_id: str
    scene_id: str
    title: str

    caption_text: str

    artwork_take_id: str
    artwork_image_path: Path
    artwork_width: int
    artwork_height: int
    artwork_sha256: str

    narration_voice_line_id: str | None = None
    voice_take_id: str | None = None
    voice_audio_path: Path | None = None


@dataclass(frozen=True, slots=True)
class ReelTimeline:
    """The full result of resolving+timing one Reel -- `frames` is
    empty (not partially populated) whenever any ERROR-severity
    diagnostic exists, the same all-or-nothing convention
    `CompiledBook.success` established: a reel with a broken reference
    never produces a partially-timed output."""

    reel_id: str
    book_id: str
    title: str
    frames: tuple[TimelineFrame, ...]
    total_duration_ms: int
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)

    @property
    def success(self) -> bool:
        from numeria_forge.diagnostics import Severity

        return not any(d.severity == Severity.ERROR for d in self.diagnostics)
