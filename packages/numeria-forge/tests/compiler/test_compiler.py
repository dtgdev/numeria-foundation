from pathlib import Path

from numeria_forge.compiler import (
    Compiler,
    CompilerContext,
    CompilerStage,
)


class DummyStage(CompilerStage):
    @property
    def name(self) -> str:
        return "dummy"

    def execute(
        self,
        context: CompilerContext,
    ) -> None:
        context.canon["visited"] = True


def test_compiler_runs_stage() -> None:
    compiler = Compiler(
        stages=[
            DummyStage(),
        ],
    )

    context = CompilerContext(
        project_root=Path("."),
    )

    result = compiler.compile(context)

    assert result.success
    assert context.canon["visited"] is True


# v0.36.0 -- "Build Reports": Compiler.compile()'s stage loop records
# timing via execute_timed(), same as FoundationCompiler's inline
# stage calls.

def test_compiler_records_stage_timings() -> None:
    compiler = Compiler(stages=[DummyStage()])
    context = CompilerContext(project_root=Path("."))

    compiler.compile(context)

    assert len(context.stage_timings) == 1
    assert context.stage_timings[0].name == "DummyStage"
