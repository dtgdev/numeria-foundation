"""`CurriculumPlanner`: what should students learn, when, in what order
(v0.22.0 -- "Curriculum Compiler, scoped core"; updated in v0.26.0 --
"Unified Semantic API" -- to take only a `KnowledgeQuery`, dropping
the redundant `canon: Canon` parameter it previously took alongside
it. `query.canon` already has everything `canon` was used for
(`.root`, `.by_type("Lesson")` -> `query.entities_of_type("Lesson")`)
-- this closes the same graph-bypass gap v0.25.0 closed for
`PackageSelector`/`GenerateMissingAssetsStage`, one version later,
for curriculum planning specifically).

Answers exactly the three questions the v0.22 proposal's Curriculum
Planner/Dependency Resolver/Sequencer/Pacing Engine sections ask, for
one grade band at a time, by composing already-existing or
newly-wired-in machinery -- no new graph engine, no new prerequisite
data source:

* "What should students learn?" -- every Lesson entity in the real
  Canon tagged `grade_band: <target>`.
* "In what order?" -- `curriculum.sequencing.sequence_lessons`, keyed
  off `context.topological_order` (`TopologicalOrderStage`, v0.15.0).
* "When?" -- `curriculum.pacing.build_pacing_schedule`.

Standards mapping, differentiation, rubrics, and Units are not part of
`CurriculumPlanner` -- see `docs/architecture/CURRICULUM_COMPILER.md`
for why (no real Canon data to resolve them from as of v0.22.0).

The grade band catalog (`knowledge/curriculum/grade-bands.yaml`) is
treated as advisory, not load-bearing: it existed, unread, before
v0.22.0, and no Foundation (including ones `forge init` scaffolds
today) is required to have it. A missing or malformed catalog, or a
`target_grade_band` the catalog doesn't declare, is a WARNING -- Forge
still plans from whatever Lessons actually declare that `grade_band`,
the same way `DependencyGraphValidator`/`TopologicalOrderStage` treat a
missing ontology file as "nothing to check," not a build-breaking
ERROR. Only a genuine Lesson dependency problem (bubbled up from
`resolve_lesson` -- missing Concept or LearningObjective) is
ERROR-severity here, keeping "no orphan curricula allowed" scoped to
the same thing `CompileLessonsStage` already enforces per-Lesson.
"""

from __future__ import annotations

from numeria_forge.curriculum.grade_bands import GradeBandCatalogError, load_grade_bands
from numeria_forge.curriculum.model import CurriculumPlan
from numeria_forge.curriculum.pacing import DEFAULT_WEEKLY_MINUTES, build_pacing_schedule
from numeria_forge.curriculum.sequencing import sequence_lessons
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.lessons.resolver import resolve_lesson

_CATALOG_ERROR_CODE = "curriculum.grade-band-catalog-error"
_UNKNOWN_GRADE_BAND_CODE = "curriculum.unknown-grade-band"
_EMPTY_GRADE_BAND_CODE = "curriculum.empty-grade-band"
_UNFILLED_PREREQUISITE_CODE = "curriculum.unfilled-prerequisite"


class CurriculumPlanner:
    """Plans one grade band's curriculum at a time. Stateless aside
    from the pacing default -- safe to reuse across multiple `.plan()`
    calls for different grade bands against the same Canon."""

    def __init__(self, weekly_minutes: int = DEFAULT_WEEKLY_MINUTES) -> None:
        self._weekly_minutes = weekly_minutes

    def plan(
        self,
        query: KnowledgeQuery,
        topological_order: tuple[str, ...],
        target_grade_band: str,
    ) -> CurriculumPlan:
        diagnostics: list[Diagnostic] = []

        try:
            catalog = load_grade_bands(query.canon.root)
        except GradeBandCatalogError as exc:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.WARNING,
                    code=_CATALOG_ERROR_CODE,
                    message=(
                        f"could not load the grade band catalog: {exc} -- "
                        f"planning '{target_grade_band}' without validating it "
                        "against a known list of grade bands."
                    ),
                )
            )
        else:
            if not catalog.contains(target_grade_band):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=_UNKNOWN_GRADE_BAND_CODE,
                        message=(
                            f"'{target_grade_band}' is not a declared grade "
                            f"band (known bands: "
                            f"{', '.join(catalog.names()) or '(none)'}) -- "
                            "planning it anyway from whatever Lessons declare "
                            "it."
                        ),
                    )
                )

        lessons_in_band = tuple(
            lesson
            for lesson in query.entities_of_type("Lesson")
            if lesson.get("grade_band") == target_grade_band
        )

        if not lessons_in_band:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.WARNING,
                    code=_EMPTY_GRADE_BAND_CODE,
                    message=(
                        f"no Lesson entities are tagged grade_band "
                        f"'{target_grade_band}'"
                    ),
                )
            )
            return CurriculumPlan(
                grade_band=target_grade_band,
                weekly_minutes=self._weekly_minutes,
                diagnostics=tuple(diagnostics),
            )

        compiled_lessons = tuple(
            resolve_lesson(lesson, query) for lesson in lessons_in_band
        )

        for compiled in compiled_lessons:
            diagnostics.extend(compiled.diagnostics)

        ordered = sequence_lessons(compiled_lessons, topological_order)

        taught_concept_ids = {
            compiled.concept.id
            for compiled in compiled_lessons
            if compiled.concept is not None
        }

        for compiled in ordered:
            for prerequisite in compiled.prerequisite_concepts:
                if prerequisite.id not in taught_concept_ids:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=_UNFILLED_PREREQUISITE_CODE,
                            message=(
                                f"Lesson '{compiled.id}' requires Concept "
                                f"'{prerequisite.id}' ({prerequisite.get('name')}), "
                                "which has no Lesson in grade band "
                                f"'{target_grade_band}' -- it may be taught in a "
                                "different grade band, or not yet at all."
                            ),
                            location=compiled.lesson.source_path,
                        )
                    )

        weekly_schedule, pacing_diagnostics = build_pacing_schedule(
            ordered, self._weekly_minutes
        )
        diagnostics.extend(pacing_diagnostics)

        return CurriculumPlan(
            grade_band=target_grade_band,
            lessons=ordered,
            weekly_schedule=weekly_schedule,
            weekly_minutes=self._weekly_minutes,
            diagnostics=tuple(diagnostics),
        )
