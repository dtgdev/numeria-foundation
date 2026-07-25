"""Per-stage timing for the compiler pipeline (v0.36.0 -- "Build Reports").

`CompilationReport.duration_seconds` (v0.19.0) has always been
compile-wide only -- a single number bracketing the entire
`FoundationCompiler.compile()` call. With ~11 stages now running
inline every compile (plus whatever `extra_stages`/extensions add),
there was no way to tell which stage a slow compile actually spent its
time in. `StageTiming` + `execute_timed()` fix that with the smallest
possible mechanism: no `PassManager`, no stage-registry rework, just a
timing wrapper dropped in front of every existing `stage.execute(context)`
call site.

Deliberately its own module rather than living in `context.py` or
`report.py`: `context.py` needs `StageTiming` as a real (non-
`TYPE_CHECKING`) import for its `stage_timings` field, and
`execute_timed()` needs `CompilerContext` for its signature -- putting
both in either of those two modules would create an import cycle.

v0.42.0 -- "Stage Metrics": `StageTiming` gained `metrics`, answering
the question `duration_seconds` alone never could -- *why* a stage
took as long as it did. A `CompilerStage` reports its own metrics by
writing plain key/value pairs onto `context.last_stage_metrics` at any
point during its own `execute(context)` call; `execute_timed()` resets
that dict immediately before each stage runs (so one stage's metrics
can never leak into the next one's `StageTiming`) and snapshots
whatever's there into the `StageTiming` it builds afterward. This adds
no new parameter to `CompilerStage.execute(context) -> None` -- that
signature is part of the frozen v1 plugin API
(`docs/architecture/PLUGIN_API.md`) and stays exactly as it is; a
stage that has nothing to report simply never touches
`context.last_stage_metrics`, and gets an empty `metrics` dict, same
as every stage before this version.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from numeria_forge.compiler.context import CompilerContext
    from numeria_forge.compiler.stage import CompilerStage


@dataclass(frozen=True, slots=True)
class StageTiming:
    """How long one `CompilerStage.execute()` call took, plus
    whatever structured metrics (v0.42.0) that stage chose to report
    about its own run -- see this module's docstring."""

    name: str
    duration_seconds: float
    metrics: dict[str, int | float | str] = field(default_factory=dict)


def execute_timed(context: "CompilerContext", stage: "CompilerStage") -> None:
    """Run `stage.execute(context)`, recording its wall-clock duration
    (and, as of v0.42.0, any metrics it reported) onto
    `context.stage_timings` under the stage's own class name.

    The class name (`type(stage).__name__`), not `stage.name` (the
    human-readable `CompilerStage.name` property some stages
    override) -- matches every stage reference already used elsewhere
    in this codebase (log lines, docstrings, `FORGE_COMPILER.md`'s own
    stage list), and stays stable even for a stage whose `name`
    property is dynamic.

    `context.last_stage_metrics` is reset to `{}` immediately before
    `stage.execute(context)` runs -- not after -- so a stage that
    raises partway through still has whatever it managed to record so
    far reflected in the exception's surrounding state, and so the
    reset itself is never counted against the *previous* stage's
    timing window.
    """

    context.last_stage_metrics = {}
    started = time.perf_counter()
    stage.execute(context)
    context.stage_timings.append(
        StageTiming(
            name=type(stage).__name__,
            duration_seconds=time.perf_counter() - started,
            metrics=dict(context.last_stage_metrics),
        )
    )
