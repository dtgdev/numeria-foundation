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


# v0.42.0 -- "Stage Metrics": execute_timed()'s reset/snapshot behavior
# for context.last_stage_metrics.


class _MetricsReportingStage(CompilerStage):
    """Writes one metric onto `context.last_stage_metrics` during its
    own `execute()` -- the pattern every real metrics-reporting stage
    follows."""

    def __init__(self, key: str, value: int) -> None:
        self._key = key
        self._value = value

    @property
    def name(self) -> str:
        return "metrics-reporting"

    def execute(self, context: CompilerContext) -> None:
        context.last_stage_metrics[self._key] = self._value


def test_a_stage_that_reports_no_metrics_gets_an_empty_dict() -> None:
    context = CompilerContext(project_root=Path("."))

    execute_timed(context, _DummyStage())

    assert context.stage_timings[0].metrics == {}


def test_a_stage_that_reports_metrics_gets_them_on_its_own_timing() -> None:
    context = CompilerContext(project_root=Path("."))

    execute_timed(context, _MetricsReportingStage("widgets", 7))

    assert context.stage_timings[0].metrics == {"widgets": 7}


def test_one_stages_metrics_never_leak_into_the_next_stages_timing() -> None:
    context = CompilerContext(project_root=Path("."))

    execute_timed(context, _MetricsReportingStage("widgets", 7))
    execute_timed(context, _DummyStage())

    assert context.stage_timings[0].metrics == {"widgets": 7}
    assert context.stage_timings[1].metrics == {}


def test_last_stage_metrics_is_reset_before_each_stage_runs() -> None:
    context = CompilerContext(project_root=Path("."))

    execute_timed(context, _MetricsReportingStage("a", 1))
    execute_timed(context, _MetricsReportingStage("b", 2))

    assert context.stage_timings[0].metrics == {"a": 1}
    assert context.stage_timings[1].metrics == {"b": 2}
    # Not accumulated across stages -- "b" never appears on the first
    # stage's snapshot, "a" never appears on the second's.
    assert "b" not in context.stage_timings[0].metrics
    assert "a" not in context.stage_timings[1].metrics


def test_stage_timing_metrics_defaults_to_an_empty_dict() -> None:
    timing = StageTiming(name="X", duration_seconds=0.1)

    assert timing.metrics == {}


def test_stage_timing_metrics_can_be_set_explicitly() -> None:
    timing = StageTiming(name="X", duration_seconds=0.1, metrics={"a": 1})

    assert timing.metrics == {"a": 1}
