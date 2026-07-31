"""`build_manifest()` -- the Manifest link at the end of the brief's
own chain (Book -> Reel -> Scene Timing -> Caption Timeline -> Voice
Timeline -> Artwork Timeline -> Manifest): a `ReelTimeline` serialized
to a plain dict, ready for `json.dumps()`. Mirrors
`books.pipeline._build_manifest()`'s own rationale exactly --
deliberately no wall-clock timestamp field, so two compiles of the
same unchanged Canon produce byte-identical JSON (Compiler Law #1).

Asset paths are relative (`assets/artwork/<take_id>.png`,
`assets/voice/<take_id>.wav`), matching `book.pipeline`'s own
`assets/scene-artwork/<take_id>.png` convention -- stable across
machines, never an absolute filesystem path.
"""

from __future__ import annotations

from numeria_forge.reel.models import ReelTimeline, TimelineFrame


def artwork_asset_path(frame: TimelineFrame) -> str:
    return f"assets/artwork/{frame.artwork_take_id}.png"


def voice_asset_path(frame: TimelineFrame) -> str | None:
    if frame.voice_take_id is None:
        return None
    return f"assets/voice/{frame.voice_take_id}.wav"


def build_manifest(timeline: ReelTimeline) -> dict:
    return {
        "reel_id": timeline.reel_id,
        "book_id": timeline.book_id,
        "title": timeline.title,
        "frame_count": len(timeline.frames),
        "total_duration_ms": timeline.total_duration_ms,
        "frames": [
            {
                "frame_number": frame.frame_number,
                "start_ms": frame.start_ms,
                "duration_ms": frame.duration_ms,
                "duration_source": frame.duration_source,
                "page_id": frame.page_id,
                "scene_id": frame.scene_id,
                "title": frame.title,
                "caption_text": frame.caption_text,
                "artwork_take_id": frame.artwork_take_id,
                "artwork_asset": artwork_asset_path(frame),
                "artwork_width": frame.artwork_width,
                "artwork_height": frame.artwork_height,
                "artwork_sha256": frame.artwork_sha256,
                "narration_voice_line_id": frame.narration_voice_line_id,
                "voice_take_id": frame.voice_take_id,
                "voice_asset": voice_asset_path(frame),
                # v1.22.0 -- "Caption Safe Zone".
                "composition_bible_id": frame.composition_bible_id,
            }
            for frame in timeline.frames
        ],
    }
