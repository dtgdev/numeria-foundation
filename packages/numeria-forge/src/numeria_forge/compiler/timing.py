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
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from numeria_forge.compiler.context import CompilerContext
    from numeria_forge.compiler.stage import CompilerStage


@dataclass(frozen=True, slots=True)
class StageTiming:
    """How long one `CompilerStage.execute()` call took."""

    name: str
    duration_seconds: float


def execute_timed(context: "CompilerContext", stage: "CompilerStage") -> None:
    """Run `stage.execute(context)`, recording its wall-clock duration
    onto `context.stage_timings` under the stage's own class name.

    The class name (`type(stage).__name__`), not `stage.name` (the
    human-readable `CompilerStage.name` property some stages
    override) -- matches every stage reference already used elsewhere
    in this codebase (log lines, docstrings, `FORGE_COMPILER.md`'s own
    stage list), and stays stable even for a stage whose `name`
    property is dynamic.
    """

    started = time.perf_counter()
    stage.execute(context)
    context.stage_timings.append(
        StageTiming(
            name=type(stage).__name__,
            duration_seconds=time.perf_counter() - started,
        )
    )
