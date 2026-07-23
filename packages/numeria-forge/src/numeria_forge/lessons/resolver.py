"""Resolve a Lesson entity's dependency graph into a `CompiledLesson`
(v0.20.0 -- "Lesson Compiler").

`resolve_lesson` is a thin composition of `KnowledgeQuery` calls that
already exist -- `related()`, `prerequisites_of()` -- no new graph
traversal is implemented here. This is deliberate: the v0.20.0 gap
analysis found that "resolve concepts / resolve characters / resolve
story / resolve relationships / validate dependencies" from the
original Lesson Compiler vision doc is exactly what `KnowledgeQuery`
was already built to answer (v0.16.0-v0.19.0); a Lesson Compiler that
reimplemented graph walking would be a second, parallel query layer
next to the one that already exists, which is exactly the kind of
duplication ADR-0008 and the "views over one Canon" design (see
`docs/architecture/CANONICAL_KNOWLEDGE_MODEL.md`) argue against.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.lessons.model import CompiledLesson

DIAGNOSTIC_CODE = "canon.lessons.orphan"


def resolve_lesson(lesson: CanonEntity, query: KnowledgeQuery) -> CompiledLesson:
    """Resolve `lesson`'s full dependency graph via `query`.

    Never raises -- an entity that's missing a required relationship
    (no TEACHES_CONCEPT, no TEACHES_OBJECTIVE) comes back as a
    `CompiledLesson` with `.success is False` and the relevant ERROR
    diagnostics attached, so a caller can compile every Lesson in a
    Canon and collect every problem in one pass rather than stopping
    at the first broken one.
    """

    diagnostics: list[Diagnostic] = []

    concept = _first(query.related(lesson.id, "TEACHES_CONCEPT"))
    if concept is None:
        diagnostics.append(
            Diagnostic(
                severity=Severity.ERROR,
                code=DIAGNOSTIC_CODE,
                message=(
                    f"Lesson '{lesson.id}' has no TEACHES_CONCEPT "
                    "relationship -- a lesson must teach a Concept."
                ),
                location=lesson.source_path,
            )
        )

    learning_objective = _first(query.related(lesson.id, "TEACHES_OBJECTIVE"))
    if learning_objective is None:
        diagnostics.append(
            Diagnostic(
                severity=Severity.ERROR,
                code=DIAGNOSTIC_CODE,
                message=(
                    f"Lesson '{lesson.id}' has no TEACHES_OBJECTIVE "
                    "relationship -- a lesson must have a learning "
                    "objective."
                ),
                location=lesson.source_path,
            )
        )

    prerequisite_concepts = (
        query.prerequisites_of(concept.id) if concept is not None else ()
    )

    scenes = query.related(lesson.id, "USES_SCENE")
    if not scenes:
        diagnostics.append(
            Diagnostic(
                severity=Severity.WARNING,
                code=DIAGNOSTIC_CODE,
                message=(
                    f"Lesson '{lesson.id}' has no USES_SCENE "
                    "relationship -- no story context. Not required, "
                    "but most lessons reference one."
                ),
                location=lesson.source_path,
            )
        )

    characters = _dedupe_sorted(
        character
        for scene in scenes
        for character in query.related(scene.id, "FEATURES_CHARACTER")
    )

    activities = query.related(lesson.id, "PART_OF_LESSON", direction="incoming")
    assessments = query.related(lesson.id, "EVALUATES_LESSON", direction="incoming")

    return CompiledLesson(
        lesson=lesson,
        concept=concept,
        learning_objective=learning_objective,
        prerequisite_concepts=prerequisite_concepts,
        scenes=scenes,
        characters=characters,
        activities=activities,
        assessments=assessments,
        diagnostics=tuple(diagnostics),
    )


def _first(entities: tuple[CanonEntity, ...]) -> CanonEntity | None:
    return entities[0] if entities else None


def _dedupe_sorted(entities) -> tuple[CanonEntity, ...]:
    by_id = {entity.id: entity for entity in entities}
    return tuple(by_id[entity_id] for entity_id in sorted(by_id))
