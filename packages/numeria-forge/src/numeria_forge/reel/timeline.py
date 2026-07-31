"""`build_timeline()` -- BuildReelTimelineStage: turns a `ResolvedReel`
(raw Canon entity references, possibly incomplete if resolution found
problems) into an immutable `ReelTimeline` of fully-resolved
`TimelineFrame`s with real, computed durations and cumulative start
times. Mirrors `books.composer.compose_book()`'s shape and its "only
called when `resolved.diagnostics` contains no ERROR" precondition --
`pipeline.py` is what enforces that gate, this module assumes it
already holds.

Duration is never guessed when a real fact already exists: a frame
whose narration resolved a published `VoiceTake` uses that take's own
`duration_seconds` (computed once, at generation time, by
`numeria_forge.voice.pipeline` -- see v0.74.1's real WAV-duration
fix) -- read, not recomputed, the same "governed in exactly one
place" rule this whole Canon runs on. Only a frame with no published
narration voice take falls back to `FALLBACK_FRAME_DURATION_MS`,
exactly mirroring `PlayMode.tsx`'s own fixed-interval fallback.
"""

from __future__ import annotations

import hashlib

from numeria_forge.reel.models import (
    FALLBACK_FRAME_DURATION_MS,
    ReelTimeline,
    TimelineFrame,
)
from numeria_forge.reel.resolver import ResolvedReel


def build_timeline(resolved: ResolvedReel) -> ReelTimeline:
    frames: list[TimelineFrame] = []
    cursor_ms = 0

    for index, resolved_page in enumerate(
        sorted(
            resolved.pages,
            key=lambda p: p.page.page_number or 0,
        )
    ):
        page = resolved_page.page
        scene = page.scene
        narration = page.narration
        artwork_take = page.artwork_take

        assert scene is not None
        assert narration is not None
        assert artwork_take is not None

        image = artwork_take.get("image") or {}
        image_format = image.get("format") or "png"
        take_directory = artwork_take.source_path.parent
        image_path = take_directory / f"image.{image_format}"
        image_bytes = image_path.read_bytes()

        voice_take = resolved_page.voice_take
        if voice_take is not None:
            # `duration_seconds` lives nested under the take's own
            # `audio:` block (alongside `path`/`format`/...), not at
            # the entity's top level -- see any real VoiceTake
            # entity.yaml (e.g. NUM-TAKE-000013).
            voice_audio = voice_take.get("audio") or {}
            duration_ms = round(float(voice_audio.get("duration_seconds") or 0) * 1000)
            duration_source = "voice"
            audio_path = voice_take.source_path.parent / (voice_audio.get("path") or "audio.wav")
        else:
            duration_ms = FALLBACK_FRAME_DURATION_MS
            duration_source = "fallback"
            audio_path = None

        frames.append(
            TimelineFrame(
                frame_number=index + 1,
                start_ms=cursor_ms,
                duration_ms=duration_ms,
                duration_source=duration_source,
                page_id=page.book_page.id,
                scene_id=scene.id,
                title=scene.get("name") or scene.id,
                caption_text=(narration.get("text") or "").strip(),
                artwork_take_id=artwork_take.id,
                artwork_image_path=image_path,
                artwork_width=int(image.get("width") or 0),
                artwork_height=int(image.get("height") or 0),
                artwork_sha256=hashlib.sha256(image_bytes).hexdigest(),
                narration_voice_line_id=(
                    resolved_page.narration_voice_line.id
                    if resolved_page.narration_voice_line
                    else None
                ),
                voice_take_id=voice_take.id if voice_take else None,
                voice_audio_path=audio_path,
                # v1.22.0 -- straight off this frame's own real
                # ArtworkTake's own real provenance, never re-derived.
                composition_bible_id=(
                    (artwork_take.get("generation") or {}).get("composition_bible_id")
                ),
            )
        )

        cursor_ms += duration_ms

    return ReelTimeline(
        reel_id=resolved.reel.id,
        book_id=resolved.book.id,
        title=resolved.reel.get("name") or resolved.book.get("title") or resolved.reel.id,
        frames=tuple(frames),
        total_duration_ms=cursor_ms,
        diagnostics=resolved.diagnostics,
    )
