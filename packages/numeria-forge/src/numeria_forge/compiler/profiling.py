"""`forge compile --profile` -- function-level profiling of a compile
(v0.41.0 -- "Compiler Profiling").

v0.36.0's `stage_timings` already answers "which of the ~11 top-level
stages was slow" -- one wall-clock number per `CompilerStage.execute()`
call. It deliberately can't answer the next question: *why* was that
stage slow -- which function inside it actually spent the time? That
needs a real profiler, not a bigger stopwatch. This module is the
smallest thing that answers it: run the whole compile under Python's
built-in `cProfile`, and format the result as a plain-text report a
person can read without installing anything else.

Deliberately does not attribute profiled time back to individual
`CompilerStage`s -- `cProfile` records per-function call statistics
for the whole profiled call, not per-stage boundaries, and correlating
the two would mean either instrumenting every stage boundary with its
own `Profile.enable()`/`disable()` pair (real overhead, multiplied by
however many stages run) or post-hoc guessing which functions belong
to which stage from qualified names alone (unreliable -- `CanonLoader`
methods run during `LoadCanonStage`, but so does generic infrastructure
like `Path.read_bytes` or PyYAML's C parser, shared by every stage).
`stage_timings` already gives the per-stage view; this gives the
whole-compile function-level view. Reading both together answers "slow
stage" and "slow function" without conflating the two.
"""

from __future__ import annotations

import cProfile
import io
import pstats
from pathlib import Path

from numeria_forge.infrastructure.repository import RepositoryWriter

#: Where `write_profile_report` places its output, alongside
#: `compile.json`/`diagnostics.{json,md}` -- same reasoning as every
#: other `build/reports/` file: overwritten unconditionally on every
#: `--profile` compile, nothing hand-authored here to protect.
PROFILE_REPORT_FILENAME = "profile.txt"

#: How many functions to list in each of the two ranked sections
#: below. Arbitrary but generous -- a real compile touches thousands
#: of distinct functions (stdlib, PyYAML, Jinja2, this codebase's
#: own), and the point of a top-N cutoff is to keep the report
#: scannable, not to be a complete call-count dump (that's what the
#: raw `pstats.Stats` object underneath is for, if a future version
#: adds a way to export it -- see "What's deferred").
DEFAULT_LIMIT = 30


def format_profile_report(profiler: cProfile.Profile, *, limit: int = DEFAULT_LIMIT) -> str:
    """A human-readable text report from a `cProfile.Profile` that has
    already been run (`enable()`/`disable()` called around the
    profiled code) -- two ranked views over the same underlying call
    statistics:

    * **By cumulative time** (`cumtime` -- includes time spent in
      functions it called): the closest thing to "where did the wall
      clock actually go," since a function low on its own but calling
      into something expensive still shows up high here.
    * **By own time** (`tottime` -- excludes time spent in functions
      it called): "which function's own code, specifically, is slow,"
      useful once cumulative time has pointed at a broad area (e.g.
      "most of it's in `LoadCanonStage`") and the next question is
      which specific line of code inside it.

    Both are the same `pstats.Stats` sorting `python -m cProfile`
    itself offers (`-s cumulative`/`-s tottime`) -- deliberately
    familiar to anyone who has ever profiled a Python program before,
    rather than a bespoke format.
    """

    lines = [
        "# Compiler Profile",
        "",
        f"Top {limit} functions by cumulative time (`cumtime` -- includes "
        "time spent in functions this one called):",
        "",
        _render_stats_table(profiler, sort_by="cumulative", limit=limit),
        f"Top {limit} functions by own time (`tottime` -- excludes time "
        "spent in functions this one called):",
        "",
        _render_stats_table(profiler, sort_by="tottime", limit=limit),
    ]

    return "\n".join(lines) + "\n"


def _render_stats_table(
    profiler: cProfile.Profile, *, sort_by: str, limit: int
) -> str:
    """`pstats.Stats.print_stats` writes straight to a stream rather
    than returning a string -- `io.StringIO` captures that output so
    it can be embedded in `format_profile_report`'s own report instead
    of going to Forge's real stdout."""

    buffer = io.StringIO()
    stats = pstats.Stats(profiler, stream=buffer)
    stats.sort_stats(sort_by)
    stats.print_stats(limit)

    return buffer.getvalue()


def write_profile_report(
    build_directory: Path,
    profiler: cProfile.Profile,
    *,
    writer: RepositoryWriter | None = None,
) -> Path:
    """Write `format_profile_report`'s output to
    `build_directory/reports/profile.txt`, matching where every other
    compile report already lives (`write_build_reports`)."""

    writer = writer or RepositoryWriter()
    destination = build_directory / "reports" / PROFILE_REPORT_FILENAME

    return writer.write(
        destination=destination,
        content=format_profile_report(profiler),
        overwrite=True,
    )
