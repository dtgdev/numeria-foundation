"""Unit tests for `numeria_forge.compiler.profiling` (v0.41.0 --
"Compiler Profiling").

Exercises `format_profile_report`/`write_profile_report` directly
against a real, small `cProfile.Profile` run -- independent of any
compiler stage or `FoundationCompiler` -- see
`tests/compiler/test_foundation_compiler.py` and
`tests/integration/test_compiler_determinism.py` for the end-to-end
behavior through a real compile.
"""

from __future__ import annotations

import cProfile
from pathlib import Path

from numeria_forge.compiler.profiling import (
    PROFILE_REPORT_FILENAME,
    format_profile_report,
    write_profile_report,
)


def _named_function_that_recurses(depth: int) -> int:
    """A function with a recognizable name and a real, if tiny,
    cumulative-time footprint (it calls itself), so the profiler has
    something non-trivial to report on."""

    if depth <= 0:
        return 0
    return 1 + _named_function_that_recurses(depth - 1)


def _profiled_run() -> cProfile.Profile:
    profiler = cProfile.Profile()
    profiler.enable()
    _named_function_that_recurses(50)
    profiler.disable()
    return profiler


def test_format_profile_report_has_both_ranked_sections() -> None:
    report = format_profile_report(_profiled_run())

    assert "Top 30 functions by cumulative time" in report
    assert "Top 30 functions by own time" in report
    assert "_named_function_that_recurses" in report


def test_format_profile_report_respects_the_limit_argument() -> None:
    report = format_profile_report(_profiled_run(), limit=3)

    assert "Top 3 functions by cumulative time" in report
    assert "Top 3 functions by own time" in report


def test_write_profile_report_writes_under_reports_directory(tmp_path: Path) -> None:
    build_directory = tmp_path / "build"

    destination = write_profile_report(build_directory, _profiled_run())

    assert destination == build_directory / "reports" / PROFILE_REPORT_FILENAME
    assert destination.is_file()
    assert "_named_function_that_recurses" in destination.read_text(encoding="utf-8")


def test_write_profile_report_overwrites_an_existing_report(tmp_path: Path) -> None:
    build_directory = tmp_path / "build"
    destination = build_directory / "reports" / PROFILE_REPORT_FILENAME
    destination.parent.mkdir(parents=True)
    destination.write_text("stale content from a previous run", encoding="utf-8")

    write_profile_report(build_directory, _profiled_run())

    assert "stale content from a previous run" not in destination.read_text(
        encoding="utf-8"
    )
