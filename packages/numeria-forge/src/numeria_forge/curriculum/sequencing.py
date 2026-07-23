"""Order a grade band's Lessons into instructional sequence (v0.22.0).

Not a new dependency-resolution engine -- `context.topological_order`
(`TopologicalOrderStage`, v0.15.0) already computes a deterministic,
ontology-driven topological order over every Concept in the whole
Canon via `REQUIRES`. Sequencing a grade band's Lessons is just
sorting them by where their taught Concept falls in that
already-computed order: a Lesson teaching a Concept with no
unmet prerequisites among the Canon's Concepts sorts first.

One subtlety, inherited from `KnowledgeQuery._ordered_path`
(`numeria_forge.knowledge.query`): `REQUIRES` edges point from the
dependent Concept to its prerequisite (`Derivative REQUIRES Limit` is
an edge *from* Derivative *to* Limit), so raw `topological_sort`
output (built for "for edge A->B, A before B") lists Derivative
*before* Limit -- backwards for instructional order. `KnowledgeQuery`
handles this by reversing the whole-graph order before scoping it down
to one entity's path; `sequence_lessons` takes the same *raw*
`topological_order` (e.g. `context.topological_order`, un-reversed)
and reverses it internally for the same reason, so every caller can
hand it the same value `TopologicalOrderStage` already computed
without needing to know about this direction quirk.

This is deliberately Concept-order, not Lesson-order: two Lessons
could in principle teach the same Concept (not true of any Lesson in
the real Canon today, but not prevented by the schema either), and
`REQUIRES` is only ever declared between Concepts, never directly
between Lessons -- inventing a separate Lesson-to-Lesson ordering
relationship would be new Canon surface with no real content behind
it (the same trap the v0.22 gap analysis flagged for standards/
differentiation/rubrics/units).
"""

from __future__ import annotations

from numeria_forge.lessons.model import CompiledLesson


def sequence_lessons(
    lessons: tuple[CompiledLesson, ...],
    topological_order: tuple[str, ...],
) -> tuple[CompiledLesson, ...]:
    """Order `lessons` by their taught Concept's position in
    `topological_order` -- the *raw*, dependent-first order
    `topological_sort`/`context.topological_order` produce (see the
    module docstring for why this function reverses it internally
    rather than requiring an already-reversed input).

    A Lesson whose Concept failed to resolve (`lesson.concept is
    None` -- already an ERROR diagnostic from `resolve_lesson`) or
    whose Concept isn't present in `topological_order` (not part of
    any `acyclic`/`REQUIRES` chain -- legitimate, not an error) sorts
    after every Concept-ordered Lesson, in Lesson-id order, so the
    result is always a total, deterministic order regardless of how
    much of the dependency graph is actually populated.
    """

    earliest_first_order = tuple(reversed(topological_order))

    position_by_concept_id = {
        concept_id: index for index, concept_id in enumerate(earliest_first_order)
    }

    def sort_key(lesson: CompiledLesson) -> tuple[int, int, str]:
        concept_id = lesson.concept.id if lesson.concept is not None else None
        position = position_by_concept_id.get(concept_id) if concept_id else None

        if position is None:
            # Unordered: sorts after every ordered lesson (tier 1,
            # not 0), tiebroken by lesson id for determinism.
            return (1, 0, lesson.id)

        return (0, position, lesson.id)

    return tuple(sorted(lessons, key=sort_key))
