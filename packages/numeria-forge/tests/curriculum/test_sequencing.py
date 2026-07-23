from __future__ import annotations

from pathlib import Path

from numeria_forge.curriculum.sequencing import sequence_lessons
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.lessons.model import CompiledLesson


def _concept(concept_id: str) -> CanonEntity:
    return CanonEntity(
        id=concept_id, type="Concept", source_path=Path(f"{concept_id}.yaml"),
        data={"name": concept_id},
    )


def _lesson(lesson_id: str, concept: CanonEntity | None) -> CompiledLesson:
    entity = CanonEntity(
        id=lesson_id, type="Lesson", source_path=Path(f"{lesson_id}.yaml"),
        data={"name": lesson_id},
    )
    return CompiledLesson(lesson=entity, concept=concept)


def test_orders_by_topological_position_of_taught_concept() -> None:
    # `topological_order` is *raw* (dependent-first): CON-B requires
    # CON-A, so raw topological_sort output lists CON-B before CON-A
    # (see the module docstring on the REQUIRES direction quirk this
    # function corrects for internally) -- the instructional order
    # this produces should still be CON-A, then CON-B.
    con_a, con_b = _concept("CON-A"), _concept("CON-B")
    lesson_b = _lesson("LESSON-B", con_b)
    lesson_a = _lesson("LESSON-A", con_a)

    ordered = sequence_lessons((lesson_b, lesson_a), ("CON-B", "CON-A"))

    assert [lesson.id for lesson in ordered] == ["LESSON-A", "LESSON-B"]


def test_lessons_with_unordered_concepts_sort_after_ordered_ones() -> None:
    con_a = _concept("CON-A")
    lesson_unordered = _lesson("LESSON-Z", _concept("CON-UNKNOWN"))
    lesson_ordered = _lesson("LESSON-A", con_a)

    ordered = sequence_lessons((lesson_unordered, lesson_ordered), ("CON-A",))

    assert [lesson.id for lesson in ordered] == ["LESSON-A", "LESSON-Z"]


def test_lessons_with_no_resolved_concept_sort_after_ordered_ones() -> None:
    lesson_no_concept = _lesson("LESSON-NONE", None)
    lesson_ordered = _lesson("LESSON-A", _concept("CON-A"))

    ordered = sequence_lessons((lesson_no_concept, lesson_ordered), ("CON-A",))

    assert [lesson.id for lesson in ordered] == ["LESSON-A", "LESSON-NONE"]


def test_unordered_lessons_are_tiebroken_by_id() -> None:
    lesson_z = _lesson("LESSON-Z", None)
    lesson_a = _lesson("LESSON-A", None)

    ordered = sequence_lessons((lesson_z, lesson_a), ())

    assert [lesson.id for lesson in ordered] == ["LESSON-A", "LESSON-Z"]


def test_empty_input_returns_empty_tuple() -> None:
    assert sequence_lessons((), ("CON-A",)) == ()
