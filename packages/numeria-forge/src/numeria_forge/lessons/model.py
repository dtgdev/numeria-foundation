"""The canonical, compiled Lesson domain object (v0.20.0 -- "Lesson Compiler").

`CompiledLesson` is what `resolve_lesson` (`numeria_forge.lessons.resolver`)
produces: the real `Lesson` `CanonEntity` plus everything reachable from
it through the relationship graph -- its Concept, its LearningObjective,
the Scenes/Characters it draws on for story, the Activities and
Assessments that reference it, and its Concept's prerequisite chain --
resolved once, up front, so publishing (`CompileLessonsStage`) never has
to walk the graph itself.

Deliberately scoped to what the real Canon actually models today. The
original "Lesson Compiler" vision sketched a richer model (activities,
teacher_notes, student_notes, extensions as first-class Lesson fields;
curriculum-standard mappings; multi-language) -- none of that exists as
real Canon data yet (see the v0.20.0 gap analysis this package
originates from), so `CompiledLesson` does not invent placeholder
fields for it. What's here is exactly what's resolvable from the real
relationship types a Lesson participates in: `TEACHES_CONCEPT`,
`TEACHES_OBJECTIVE`, `USES_SCENE`, `EVALUATES_LESSON` (incoming),
`PART_OF_LESSON` (incoming), plus `REQUIRES` (via
`KnowledgeQuery.prerequisites_of`) and `FEATURES_CHARACTER` on each
resolved Scene.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.entity import CanonEntity


@dataclass(frozen=True, slots=True)
class CompiledLesson:
    """A Lesson entity plus its fully resolved dependency graph."""

    lesson: CanonEntity

    #: The Concept this lesson teaches (via TEACHES_CONCEPT), or None
    #: if the lesson has no such relationship -- an ERROR-severity
    #: diagnostic, not silently tolerated (see `resolver.py`).
    concept: CanonEntity | None = None

    #: The LearningObjective this lesson teaches (via
    #: TEACHES_OBJECTIVE), or None -- also ERROR-severity when missing.
    learning_objective: CanonEntity | None = None

    #: Everything the lesson's Concept transitively requires, nearest
    #: first (KnowledgeQuery.prerequisites_of) -- what a learner needs
    #: to already know before this lesson.
    prerequisite_concepts: tuple[CanonEntity, ...] = ()

    #: Scenes this lesson uses for its story-based learning experience
    #: (via USES_SCENE). Optional -- WARNING, not ERROR, when empty;
    #: not every lesson is required to reference a Scene.
    scenes: tuple[CanonEntity, ...] = ()

    #: Characters appearing in any of `scenes` (via each Scene's
    #: FEATURES_CHARACTER), deduplicated and sorted by id.
    characters: tuple[CanonEntity, ...] = ()

    #: Activities that reference this lesson (incoming PART_OF_LESSON).
    activities: tuple[CanonEntity, ...] = ()

    #: Assessments that evaluate this lesson (incoming EVALUATES_LESSON).
    assessments: tuple[CanonEntity, ...] = ()

    #: Structured findings from resolution -- missing/broken
    #: dependencies, using the one shared Diagnostic/Severity type
    #: (numeria_forge.diagnostics), not a second diagnostic system.
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)

    @property
    def id(self) -> str:
        return self.lesson.id

    @property
    def title(self) -> str:
        return self.lesson.get("name") or self.lesson.get("title") or self.lesson.id

    @property
    def summary(self) -> str:
        return (self.lesson.get("summary") or "").strip()

    @property
    def grade_band(self) -> str:
        return self.lesson.get("grade_band") or ""

    @property
    def estimated_duration_minutes(self) -> int | None:
        return self.lesson.get("estimated_duration_minutes")

    @property
    def errors(self) -> tuple[Diagnostic, ...]:
        return tuple(d for d in self.diagnostics if d.severity is Severity.ERROR)

    @property
    def warnings(self) -> tuple[Diagnostic, ...]:
        return tuple(d for d in self.diagnostics if d.severity is Severity.WARNING)

    @property
    def success(self) -> bool:
        """False if any dependency resolution error was found --
        "no orphan lessons allowed": a Lesson with no Concept or no
        LearningObjective cannot be published as a compiled lesson.
        Missing story (Scenes/Characters) is a WARNING and does not
        affect this -- optional, not required.
        """

        return len(self.errors) == 0
