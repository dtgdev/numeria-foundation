"""`forge curriculum` -- the Curriculum Compiler (v0.22.0), on top of
the same `CanonicalKnowledgeModel` `forge graph`/`forge learn` already
build.

    forge curriculum plan <grade-band>   -- the sequenced, paced
                                             CurriculumPlan for one
                                             grade band, without
                                             running a full `forge
                                             compile`

Mirrors `forge learn`'s shape: a learner/planner-facing entry point
over machinery that already exists (`CurriculumPlanner`,
`numeria_forge.curriculum`), not a second implementation. Read-only --
does not write `build/curriculum/`; that's `forge compile`'s job, via
`CompileCurriculumStage`.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

curriculum_app = typer.Typer(
    help="Plan a sequenced, paced curriculum for one grade band.",
    no_args_is_help=True,
)

PATH_HELP = (
    "Foundation root (containing numeria.yaml), a directory containing "
    "knowledge/, or a knowledge root itself. Defaults to the current "
    "directory."
)


def _model_and_order(path: Path | None):
    from numeria_forge.semantics import RelationshipOntology, topological_sort
    from numeria_forge.knowledge import CanonicalKnowledgeModel

    target = path if path is not None else Path.cwd()
    knowledge_root = resolve_knowledge_root(target)

    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    try:
        ontology = RelationshipOntology.load(
            knowledge_root / "ontology" / "relationship-types.yaml"
        )
        topological_order = topological_sort(
            model.graph, types=ontology.acyclic_type_names()
        )
    except Exception:
        # Same fail-open behavior as TopologicalOrderStage -- an
        # unloadable ontology or a genuine cycle isn't this command's
        # problem to diagnose (forge validate / forge graph already
        # do); sequencing just falls back to id order for this run.
        topological_order = ()

    return model, topological_order


@curriculum_app.command("plan")
def plan_command(
    grade_band: str,
    path: Path = typer.Argument(None, help=PATH_HELP),
    weekly_minutes: int = typer.Option(
        None,
        "--weekly-minutes",
        help="Instructional minutes per week (default: 225 -- 45 min x 5 days).",
    ),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """The sequenced, paced CurriculumPlan for GRADE_BAND.

    Every Lesson entity tagged `grade_band: GRADE_BAND`, ordered by
    prerequisite Concept order and grouped into weeks. Empty if no
    Lesson is tagged with that grade band (a warning, not an error);
    fails if GRADE_BAND isn't declared in
    `knowledge/curriculum/grade-bands.yaml`.
    """

    from numeria_forge.curriculum import CurriculumPlanner, DEFAULT_WEEKLY_MINUTES

    model, topological_order = _model_and_order(path)
    planner = CurriculumPlanner(weekly_minutes=weekly_minutes or DEFAULT_WEEKLY_MINUTES)
    plan = planner.plan(model.query.canon, model.query, topological_order, grade_band)

    if as_json:
        console.print_json(
            data={
                "grade_band": plan.grade_band,
                "success": plan.success,
                "total_weeks": plan.total_weeks,
                "total_minutes": plan.total_minutes,
                "lessons": [lesson.id for lesson in plan.lessons],
                "diagnostics": [
                    {"severity": d.severity.value, "code": d.code, "message": d.message}
                    for d in plan.diagnostics
                ],
            }
        )
        return

    if not plan.success:
        console.print("[red]Plan has errors:[/red]")
        for diagnostic in plan.errors:
            console.print(f"  [red]{diagnostic.code}[/red]: {diagnostic.message}")
        return

    if not plan.lessons:
        console.print(f"(no lessons scheduled for grade band '{grade_band}')")
    else:
        console.print(
            f"[bold]{plan.grade_band}[/bold]: {len(plan.lessons)} lesson(s), "
            f"{plan.total_weeks} week(s), {plan.total_minutes} minute(s)"
        )

        for week in plan.weekly_schedule:
            console.print(f"  Week {week.week_number} ({week.total_minutes} min):")
            for lesson_id in week.lesson_ids:
                lesson = next(l for l in plan.lessons if l.id == lesson_id)
                console.print(f"    {lesson.id}: {lesson.title}")

    for diagnostic in plan.warnings:
        console.print(f"  [yellow]warning[/yellow] {diagnostic.code}: {diagnostic.message}")
