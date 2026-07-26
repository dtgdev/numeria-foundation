"""Real-data integration tests for the Reel Composition Pipeline
(v0.75.0). Mirrors `tests/integration/test_compiler_determinism.py`'s
own "prove it, don't just assert it in prose" philosophy, but against
the real repository Canon rather than a synthetic fixture -- the same
choice `numeria_forge.books` shipped with (v0.70.0 had no dedicated
pytest suite of its own either; both packages were verified against
real, governed Canon content because their whole job is resolving
*real* published takes' *real* durations, which a synthetic fixture
would have to fake anyway).

`NUM-REEL-000001` (the real Reel authored for Book 1, "The Adventures
of Detective Derivative") and its six real, OpenAI-generated,
published narration `VoiceTake`s are the fixture -- already governed,
already checked into `knowledge/`, not constructed here.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from numeria_forge.knowledge import CanonicalKnowledgeModel
from numeria_forge.reel import (
    FALLBACK_FRAME_DURATION_MS,
    build_timeline,
    compile_reel,
    resolve_reel,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
KNOWLEDGE_ROOT = REPO_ROOT / "knowledge"
REEL_ID = "NUM-REEL-000001"


def _real_query():
    model = CanonicalKnowledgeModel.build_from_root(KNOWLEDGE_ROOT)
    return model.query


@pytest.fixture(scope="module")
def query():
    return _real_query()


def test_resolve_reel_finds_the_real_book_and_six_pages(query) -> None:
    resolved = resolve_reel(REEL_ID, query)

    assert resolved.reel.id == REEL_ID
    assert resolved.book.id == "NUM-BOOK-000001"
    assert len(resolved.pages) == 6
    assert not any(d.severity.value == "error" for d in resolved.diagnostics)


def test_resolve_reel_finds_every_pages_published_narration_take(query) -> None:
    resolved = resolve_reel(REEL_ID, query)

    for page in resolved.pages:
        assert page.narration_voice_line is not None
        assert page.voice_take is not None
        assert page.voice_take.get("published") is True


def test_build_timeline_uses_real_voice_durations_not_the_fallback(query) -> None:
    resolved = resolve_reel(REEL_ID, query)
    timeline = build_timeline(resolved)

    assert len(timeline.frames) == 6
    assert timeline.success

    for frame in timeline.frames:
        assert frame.duration_source == "voice"
        # Real generated narration audio for these six scenes; never
        # exactly the guessed fallback interval, and always a
        # positive, sane number of milliseconds -- proves duration is
        # being read from the take's own real `audio.duration_seconds`
        # (nested field -- see timeline.py's own comment on the bug
        # this session's own debugging found and fixed there) rather
        # than silently defaulting to 0 or to the fallback constant.
        assert frame.duration_ms != FALLBACK_FRAME_DURATION_MS
        assert 1000 < frame.duration_ms < 60_000


def test_build_timeline_start_times_are_cumulative_and_non_overlapping(query) -> None:
    resolved = resolve_reel(REEL_ID, query)
    timeline = build_timeline(resolved)

    cursor = 0
    for frame in timeline.frames:
        assert frame.start_ms == cursor
        cursor += frame.duration_ms

    assert timeline.total_duration_ms == cursor


def test_compile_reel_writes_html_manifest_and_assets(query, tmp_path: Path) -> None:
    result = compile_reel(query=query, reel_id=REEL_ID, output_root=tmp_path)

    assert result.success
    assert result.frame_count == 6

    reel_dir = tmp_path / REEL_ID
    assert (reel_dir / "reel.html").exists()
    assert (reel_dir / "manifest.json").exists()

    manifest = json.loads((reel_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["reel_id"] == REEL_ID
    assert manifest["frame_count"] == 6
    assert len(manifest["frames"]) == 6

    for frame in manifest["frames"]:
        artwork_asset = reel_dir / frame["artwork_asset"]
        assert artwork_asset.exists()

        assert frame["voice_asset"] is not None
        voice_asset = reel_dir / frame["voice_asset"]
        assert voice_asset.exists()


def test_compile_reel_is_deterministic(query, tmp_path: Path) -> None:
    """Compiler Law #1, applied to Reels: compiling the same
    unchanged Canon twice must produce byte-identical output --
    same discipline `test_compiler_determinism.py` enforces for the
    whole pipeline, scoped here to just this one new stage's own
    artifacts."""

    output_a = tmp_path / "a"
    output_b = tmp_path / "b"

    result_a = compile_reel(query=query, reel_id=REEL_ID, output_root=output_a)
    result_b = compile_reel(query=query, reel_id=REEL_ID, output_root=output_b)

    assert result_a.success and result_b.success

    reel_dir_a = output_a / REEL_ID
    reel_dir_b = output_b / REEL_ID

    files_a = sorted(p.relative_to(reel_dir_a) for p in reel_dir_a.rglob("*") if p.is_file())
    files_b = sorted(p.relative_to(reel_dir_b) for p in reel_dir_b.rglob("*") if p.is_file())
    assert files_a == files_b

    for relative_path in files_a:
        assert (reel_dir_a / relative_path).read_bytes() == (
            reel_dir_b / relative_path
        ).read_bytes()


def test_compile_reel_unknown_id_raises() -> None:
    from numeria_forge.reel import ReelCompositionError

    query = _real_query()

    with pytest.raises(ReelCompositionError):
        resolve_reel("NUM-REEL-999999", query)
