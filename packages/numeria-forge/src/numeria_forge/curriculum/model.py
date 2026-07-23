"""The `CurriculumPlan` domain object (v0.22.0 -- "Curriculum Compiler,
scoped core").

`CurriculumPlan` is what `CurriculumPlanner.plan()` produces: every
Lesson tagged with a target grade band, sequenced by prerequisite order
and grouped into weeks -- resolved once, so publishing
(`CompileCurriculumStage`) never has to re-walk the graph or re-run
pacing itself.

Deliberately scoped to what the real Canon actually models today (same
discipline `CompiledLesson`, v0.20.0, applied): standards mappings,
differentiation tracks, rubrics, and Units are not represented here,
because no such Canon data exists yet to resolve them from. See
`docs/architecture/CURRICULUM_COMPILER.md` for the full v0.22 gap
analysis this scoping decision is based on.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.lessons.model import CompiledLesson


@dataclass(frozen=True, slots=True)
class WeekPlan:
    """One week of instruction: which lessons, how many minutes."""

    week_number: int
    lesson_ids: tuple[str, ...]
    total_minutes: int


@dataclass(frozen=True, slots=True)
class CurriculumPlan:
    """A sequenced, paced set of Lessons for one grade band."""

    grade_band: str

    #: Lessons tagged with `grade_band`, in prerequisite-respecting
    #: instructional order (see `curriculum.sequencing`). Each is a
    #: fully-resolved `CompiledLesson` (v0.20.0), not just the raw
    #: entity -- `CurriculumPlanner` reuses `resolve_lesson` rather
    #: than re-deriving Concept/LearningObjective/Scenes/etc.
    lessons: tuple[CompiledLesson, ...] = ()

    #: The pacing schedule (`curriculum.pacing`) grouping `lessons`
    #: into weeks under `weekly_minutes` of instructional time each.
    weekly_schedule: tuple[WeekPlan, ...] = ()

    #: Instructional minutes per week the pacing schedule was built
    #: against -- see `curriculum.pacing.DEFAULT_WEEKLY_MINUTES`.
    weekly_minutes: int = 0

    #: Structured findings: a grade band not found in (or an
    #: unloadable) `curriculum/grade-bands.yaml` catalog (WARNING --
    #: advisory, see `CurriculumPlanner`'s module docstring for why
    #: this doesn't block planning), an empty grade band (no Lessons
    #: tagged with it), a Lesson dependency error bubbled up from
    #: `resolve_lesson` (ERROR), an unfilled prerequisite (a Lesson's
    #: prerequisite Concept has no Lesson teaching it in this same
    #: grade band), or a Lesson missing `estimated_duration_minutes`
    #: (excluded from pacing, not silently treated as zero-cost).
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)

    @property
    def errors(self) -> tuple[Diagnostic, ...]:
        return tuple(d for d in self.diagnostics if d.severity is Severity.ERROR)

    @property
    def warnings(self) -> tuple[Diagnostic, ...]:
        return tuple(d for d in self.diagnostics if d.severity is Severity.WARNING)

    @property
    def success(self) -> bool:
        """False only if a Lesson in this grade band failed dependency
        resolution (`resolve_lesson`'s ERROR diagnostics -- missing
        Concept or LearningObjective) -- "no orphan curricula
        allowed", the same standard `CompiledLesson.success` and
        `CanonValidationReport.success` already apply at their layers.
        Grade-band-catalog concerns are WARNING-only and never affect
        this.
        """

        return len(self.errors) == 0

    @property
    def total_weeks(self) -> int:
        return len(self.weekly_schedule)

    @property
    def total_minutes(self) -> int:
        return sum(week.total_minutes for week in self.weekly_schedule)
