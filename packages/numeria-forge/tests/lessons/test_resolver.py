from __future__ import annotations

from numeria_forge.diagnostics import Severity
from numeria_forge.lessons.resolver import resolve_lesson


def test_resolve_lesson_resolves_the_full_dependency_graph(model) -> None:
    lesson = model.query.get("LESSON-1")

    compiled = resolve_lesson(lesson, model.query)

    assert compiled.success is True
    assert compiled.diagnostics == ()
    assert compiled.concept.id == "CON-DELTA"
    assert compiled.learning_objective.id == "LO-RECOGNIZE"
    assert [c.id for c in compiled.prerequisite_concepts] == ["CON-PREREQ"]
    assert [s.id for s in compiled.scenes] == ["SCN-1"]
    assert [c.id for c in compiled.characters] == ["CHR-1", "CHR-2"]
    assert [a.id for a in compiled.activities] == ["ACT-1"]
    assert [a.id for a in compiled.assessments] == ["ASMT-1"]


def test_resolve_lesson_missing_concept_is_an_error(model) -> None:
    lesson = model.query.get("LESSON-ORPHAN")

    compiled = resolve_lesson(lesson, model.query)

    assert compiled.success is False
    assert compiled.concept is None
    assert any(
        d.severity is Severity.ERROR and "TEACHES_CONCEPT" in d.message
        for d in compiled.diagnostics
    )


def test_resolve_lesson_missing_learning_objective_is_an_error(model) -> None:
    lesson = model.query.get("LESSON-ORPHAN")

    compiled = resolve_lesson(lesson, model.query)

    assert compiled.learning_objective is None
    assert any(
        d.severity is Severity.ERROR and "TEACHES_OBJECTIVE" in d.message
        for d in compiled.diagnostics
    )


def test_resolve_lesson_with_no_concept_has_no_prerequisites(model) -> None:
    lesson = model.query.get("LESSON-ORPHAN")

    compiled = resolve_lesson(lesson, model.query)

    assert compiled.prerequisite_concepts == ()


def test_resolve_lesson_missing_scenes_is_a_warning_not_an_error(model) -> None:
    lesson = model.query.get("LESSON-ORPHAN")

    compiled = resolve_lesson(lesson, model.query)

    warning_diagnostics = [
        d for d in compiled.diagnostics if d.severity is Severity.WARNING
    ]
    assert any("USES_SCENE" in d.message for d in warning_diagnostics)

    # A missing-scenes warning alone must not flip success to False --
    # only the two ERROR-severity concept/objective diagnostics do
    # that. This lesson happens to be missing both, so assert the
    # warning is present independent of the (already-covered) error
    # assertions above, rather than re-deriving `.success` here.
    assert compiled.scenes == ()
    assert compiled.characters == ()


def test_resolve_lesson_scene_present_produces_no_scene_warning(model) -> None:
    lesson = model.query.get("LESSON-1")

    compiled = resolve_lesson(lesson, model.query)

    assert not any(
        d.severity is Severity.WARNING and "USES_SCENE" in d.message
        for d in compiled.diagnostics
    )
