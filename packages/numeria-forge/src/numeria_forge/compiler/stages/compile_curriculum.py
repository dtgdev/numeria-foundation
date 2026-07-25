"""Compiler stage: compile a `CurriculumPlan` per grade band into
`curriculum-plan.md` and `curriculum-plan.yaml` (v0.22.0 -- "Curriculum
Compiler, scoped core").

v0.34.0 -- "Incremental Compilation Completion": unlike
`GenerateMissingAssetsStage`/`CompileLessonsStage`, a single entity id
can't be checked against `context.incremental_affected_entity_ids`
directly here -- a curriculum plan aggregates an entire grade band's
worth of Lessons into one artifact, so a Lesson elsewhere in the same
band changing (even one whose own id isn't otherwise "affected") can
still change that band's sequencing/pacing output. The check is
therefore band-level: a band is regenerated when
`incremental_affected_entity_ids` is None (no filtering -- every
compile before v0.27.0 and every non-incremental compile since), or
when at least one of *that band's own Lesson ids* is in the affected
set. Diagnostics are, as before, always fully recomputed regardless --
only the render-and-queue step is skipped.

    Canon
      |
      v
    LoadCanonStage / ValidateCanonStage / ... / TopologicalOrderStage /
    BuildKnowledgeModelStage
      |
      v
    CompileCurriculumStage  <- this stage
      |
      +-- discover every distinct `grade_band` value among Lesson
      |     entities (sorted, for determinism) -- there is no separate
      |     "which grades does this Foundation teach" declaration to
      |     read instead; the Lessons that actually exist define it.
      |
      +-- for each grade band:
      |     CurriculumPlanner().plan(query, topological_order,
      |       grade_band) -> CurriculumPlan (sequenced, paced Lessons +
      |       diagnostics -- see numeria_forge.curriculum). As of
      |       v0.26.0 ("Unified Semantic API"), `plan()` takes only
      |       `query` -- previously took `canon` alongside it, purely
      |       to call `canon.by_type("Lesson")`, which
      |       `query.entities_of_type("Lesson")` already covers.
      |     if CurriculumPlan.success: queue curriculum-plan.md /
      |       curriculum-plan.yaml into context.generated_assets under
      |       build/curriculum/<slug>/
      |     always: extend context.diagnostics with this plan's
      |       diagnostics -- an ERROR (unknown/unloadable grade band)
      |       fails the build and skips publishing that band ("no
      |       orphan curricula allowed", same standard
      |       CompileLessonsStage applies per-Lesson); a WARNING
      |       (empty grade band, unfilled prerequisite, missing lesson
      |       duration) does neither.
      v
    PublishGeneratedAssetsStage (unchanged -- writes whatever this
      stage queued, the same way it writes CompileLessonsStage's and
      GenerateMissingAssetsStage's output)

Deliberately writes `curriculum-plan.yaml` directly via `yaml.safe_dump`
rather than through a template, the same reasoning `CompileLessonsStage`
applied to `metadata.yaml`: structured data, not prose, so a template
adds risk without benefit. `curriculum-plan.md` is built the same way
`build_reports.py`'s diagnostics Markdown is (v0.21.0) -- a plain
string builder, not a Jinja template -- for the same reason.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.incremental import GRADE_BAND_PSEUDO_ID_PREFIX
from numeria_forge.compiler.stage import CompilerStage
from numeria_forge.curriculum.model import CurriculumPlan
from numeria_forge.curriculum.planner import CurriculumPlanner
from numeria_forge.diagnostics import Diagnostic
from numeria_forge.domain.artifacts import Artifact
from numeria_forge.domain.canon.entity import CanonEntity

#: Where compiled curriculum output lands under `build/`.
CURRICULUM_BUCKET = "curriculum"


def _slugify(grade_band: str) -> str:
    return grade_band.strip().lower().replace(" ", "-")


def _lesson_ref(compiled) -> dict[str, Any]:
    return {
        "id": compiled.id,
        "title": compiled.title,
        "concept": compiled.concept.id if compiled.concept else None,
        "estimated_duration_minutes": compiled.estimated_duration_minutes,
    }


def _plan_dict(plan: CurriculumPlan) -> dict[str, Any]:
    return {
        "grade_band": plan.grade_band,
        "success": plan.success,
        "weekly_minutes": plan.weekly_minutes,
        "total_weeks": plan.total_weeks,
        "total_minutes": plan.total_minutes,
        "lessons": [_lesson_ref(lesson) for lesson in plan.lessons],
        "weekly_schedule": [
            {
                "week": week.week_number,
                "lesson_ids": list(week.lesson_ids),
                "total_minutes": week.total_minutes,
            }
            for week in plan.weekly_schedule
        ],
        "diagnostics": [
            {
                "severity": d.severity.value,
                "code": d.code,
                "message": d.message,
            }
            for d in plan.diagnostics
        ],
    }


def _format_plan_markdown(plan: CurriculumPlan) -> str:
    lines = [f"# Curriculum Plan -- {plan.grade_band}", ""]

    if not plan.lessons:
        lines.append("No lessons scheduled.")
    else:
        lines.append(
            f"{len(plan.lessons)} lesson(s), {plan.total_weeks} week(s), "
            f"{plan.total_minutes} instructional minute(s) "
            f"(at {plan.weekly_minutes} minutes/week)."
        )
        lines.append("")
        lines.append("## Schedule")
        lines.append("")

        for week in plan.weekly_schedule:
            lines.append(f"### Week {week.week_number} ({week.total_minutes} min)")
            lines.append("")

            for lesson_id in week.lesson_ids:
                lesson = next(l for l in plan.lessons if l.id == lesson_id)
                concept_name = lesson.concept.get("name") if lesson.concept else None
                concept_text = f" -- teaches {concept_name}" if concept_name else ""
                lines.append(f"- **{lesson.id}**: {lesson.title}{concept_text}")

            lines.append("")

    if plan.diagnostics:
        lines.append("## Diagnostics")
        lines.append("")
        lines.append(
            f"{len(plan.errors)} error(s), {len(plan.warnings)} warning(s)."
        )
        lines.append("")

        for diagnostic in plan.diagnostics:
            lines.append(
                f"- **[{diagnostic.severity.value.upper()}]** "
                f"`{diagnostic.code}`: {diagnostic.message}"
            )

        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _discover_grade_bands(lessons: tuple[CanonEntity, ...]) -> tuple[str, ...]:
    bands = {lesson.get("grade_band") for lesson in lessons}
    bands.discard(None)
    bands.discard("")

    return tuple(sorted(bands))


class CompileCurriculumStage(CompilerStage):
    """Compile one `CurriculumPlan` per grade band present among Lesson
    entities, queued into `context.generated_assets`."""

    def __init__(self, planner: CurriculumPlanner | None = None) -> None:
        self._planner = planner or CurriculumPlanner()

    @property
    def name(self) -> str:
        return "compile-curriculum"

    def execute(self, context: CompilerContext) -> CompilerContext:
        if context.loaded_canon is None:
            raise RuntimeError(
                "CompileCurriculumStage requires LoadCanonStage to run first."
            )

        if context.knowledge_model is None:
            raise RuntimeError(
                "CompileCurriculumStage requires BuildKnowledgeModelStage to "
                "run first."
            )

        query = context.knowledge_model.query
        topological_order = context.topological_order

        grade_bands = _discover_grade_bands(query.entities_of_type("Lesson"))
        new_diagnostics: list[Diagnostic] = []

        affected_ids = context.incremental_affected_entity_ids

        # v0.42.0 -- "Stage Metrics".
        bands_considered = 0
        bands_regenerated = 0
        bands_reused = 0
        bands_invalid = 0
        bytes_written = 0

        for grade_band in grade_bands:
            bands_considered += 1
            plan = self._planner.plan(query, topological_order, grade_band)
            new_diagnostics.extend(plan.diagnostics)

            if not plan.success:
                # "No orphan curricula allowed" -- the same standard
                # CompileLessonsStage applies per-Lesson, applied here
                # per-band: a grade band Forge can't even resolve
                # (unknown/unloadable in the grade band catalog) isn't
                # published as an empty stub. Its ERROR diagnostic(s)
                # still surface above, failing the build.
                bands_invalid += 1
                continue

            if affected_ids is not None:
                band_lesson_ids = {
                    lesson.id for lesson in query.entities_of_type("Lesson")
                    if lesson.get("grade_band") == grade_band
                }

                if band_lesson_ids.isdisjoint(affected_ids):
                    # v0.34.0: unaffected -- no Lesson in this band
                    # changed, so this band's sequencing/pacing output
                    # can't have changed either. Diagnostics above
                    # were still fully recomputed.
                    bands_reused += 1
                    continue

            bands_regenerated += 1

            destination_root = Path(CURRICULUM_BUCKET) / _slugify(grade_band)

            markdown_destination = destination_root / "curriculum-plan.md"
            yaml_destination = destination_root / "curriculum-plan.yaml"

            markdown_content = _format_plan_markdown(plan)
            yaml_content = yaml.safe_dump(_plan_dict(plan), sort_keys=False)
            bytes_written += len(markdown_content.encode("utf-8")) + len(
                yaml_content.encode("utf-8")
            )

            context.generated_assets.append(
                Artifact(
                    destination=markdown_destination,
                    content=markdown_content,
                    media_type="text/markdown",
                )
            )

            context.generated_assets.append(
                Artifact(
                    destination=yaml_destination,
                    content=yaml_content,
                    media_type="application/yaml",
                )
            )

            # v0.34.0 -- "Incremental Compilation Completion": these
            # two artifacts belong to the whole band, not to any one
            # Lesson, so they're tracked under a synthetic
            # GRADE_BAND_PSEUDO_ID_PREFIX-prefixed pseudo-id rather
            # than any Lesson's own id -- see
            # `numeria_forge.compiler.incremental`'s module docstring.
            pseudo_id = f"{GRADE_BAND_PSEUDO_ID_PREFIX}{grade_band}"
            context.entity_destinations.setdefault(pseudo_id, []).extend(
                [str(markdown_destination), str(yaml_destination)]
            )

        context.diagnostics.extend(new_diagnostics)

        context.last_stage_metrics.update(
            {
                "bands_considered": bands_considered,
                "bands_regenerated": bands_regenerated,
                "bands_reused": bands_reused,
                "bands_invalid": bands_invalid,
                "bytes_written": bytes_written,
            }
        )

        return context
