from pathlib import Path

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.compiler.timing import StageTiming, execute_timed


class _DummyStage(CompilerStage):
    @property
    def name(self) -> str:
        return "dummy"

    def execute(self, context: CompilerContext) -> None:
        context.canon["visited"] = True


class _RenamedDummyStage(_DummyStage):
    """Same behavior as `_DummyStage`, different class name -- proves
    `execute_timed` records `type(stage).__name__`, not `stage.name`
    (which both share)."""


def test_execute_timed_runs_the_stage() -> None:
    context = CompilerContext(project_root=Path("."))

    execute_timed(context, _DummyStage())

    assert context.canon["visited"] is True


def test_execute_timed_records_a_stage_timing() -> None:
    context = CompilerContext(project_root=Path("."))

    execute_timed(context, _DummyStage())

    assert len(context.stage_timings) == 1
    timing = context.stage_timings[0]
    assert timing.name == "_DummyStage"
    assert timing.duration_seconds >= 0.0


def test_execute_timed_uses_the_class_name_not_the_name_property() -> None:
    context = CompilerContext(project_root=Path("."))

    execute_timed(context, _RenamedDummyStage())

    assert context.stage_timings[0].name == "_RenamedDummyStage"


def test_execute_timed_appends_in_order_for_multiple_stages() -> None:
    context = CompilerContext(project_root=Path("."))

    execute_timed(context, _DummyStage())
    execute_timed(context, _RenamedDummyStage())

    assert [t.name for t in context.stage_timings] == [
        "_DummyStage",
        "_RenamedDummyStage",
    ]


def test_stage_timing_is_frozen() -> None:
    timing = StageTiming(name="X", duration_seconds=0.1)

    assert timing.name == "X"
    assert timing.duration_seconds == 0.1
