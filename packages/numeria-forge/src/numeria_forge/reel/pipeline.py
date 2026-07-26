"""`compile_reel()` -- the single high-level entry point both
`CompileReelsStage` (the real compiler pipeline) and the `forge reel`
CLI commands call: resolve -> time -> render (html) -> write manifest
-> write to disk -> return a result carrying every diagnostic and
every file actually written. Mirrors `numeria_forge.books.pipeline`'s
own "one pipeline module, multiple callers" shape.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.diagnostics import Diagnostic
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.reel.manifest import build_manifest
from numeria_forge.reel.models import ReelCompositionError, ReelTimeline
from numeria_forge.reel.renderer import render_reel_html
from numeria_forge.reel.resolver import resolve_reel
from numeria_forge.reel.timeline import build_timeline


@dataclass(frozen=True, slots=True)
class ReelCompilationResult:
    reel_id: str
    success: bool
    diagnostics: tuple[Diagnostic, ...]
    written_paths: tuple[Path, ...] = field(default_factory=tuple)
    frame_count: int = 0


def compile_reel(
    *,
    query: KnowledgeQuery,
    reel_id: str,
    output_root: Path,
) -> ReelCompilationResult:
    resolved = resolve_reel(reel_id, query)  # raises ReelCompositionError

    if ReelTimeline(
        reel_id=resolved.reel.id,
        book_id=resolved.book.id,
        title="",
        frames=(),
        total_duration_ms=0,
        diagnostics=resolved.diagnostics,
    ).success is False:
        return ReelCompilationResult(
            reel_id=reel_id, success=False, diagnostics=resolved.diagnostics
        )

    timeline = build_timeline(resolved)

    reel_output_root = output_root / reel_id
    written: list[Path] = []

    html_destination = reel_output_root / "reel.html"
    html_destination.parent.mkdir(parents=True, exist_ok=True)
    html_destination.write_text(render_reel_html(timeline), encoding="utf-8")
    written.append(html_destination)

    artwork_dir = reel_output_root / "assets" / "artwork"
    artwork_dir.mkdir(parents=True, exist_ok=True)
    voice_dir = reel_output_root / "assets" / "voice"

    for frame in timeline.frames:
        artwork_destination = artwork_dir / f"{frame.artwork_take_id}.png"
        artwork_destination.write_bytes(frame.artwork_image_path.read_bytes())
        written.append(artwork_destination)

        if frame.voice_take_id is not None and frame.voice_audio_path is not None:
            voice_dir.mkdir(parents=True, exist_ok=True)
            voice_destination = voice_dir / f"{frame.voice_take_id}.wav"
            voice_destination.write_bytes(frame.voice_audio_path.read_bytes())
            written.append(voice_destination)

    manifest_destination = reel_output_root / "manifest.json"
    manifest_destination.write_text(
        json.dumps(build_manifest(timeline), indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    written.append(manifest_destination)

    return ReelCompilationResult(
        reel_id=reel_id,
        success=True,
        diagnostics=timeline.diagnostics,
        written_paths=tuple(written),
        frame_count=len(timeline.frames),
    )
