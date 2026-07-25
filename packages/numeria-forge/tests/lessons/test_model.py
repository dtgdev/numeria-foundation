from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.lessons.model import CompiledLesson


def _lesson_entity(**data: object) -> CanonEntity:
    return CanonEntity(
        id="LESSON-X", type="Lesson", source_path=Path("lesson.yaml"), data=data
    )


def test_title_prefers_name_then_title_then_falls_back_to_id() -> None:
    assert CompiledLesson(lesson=_lesson_entity(name="Noticing Delta")).title == (
        "Noticing Delta"
    )
    assert CompiledLesson(lesson=_lesson_entity(title="Fallback Title")).title == (
        "Fallback Title"
    )
    assert CompiledLesson(lesson=_lesson_entity()).title == "LESSON-X"


def test_summary_is_stripped_of_surrounding_whitespace() -> None:
    lesson = CompiledLesson(lesson=_lesson_entity(summary="  A summary.\n"))

    assert lesson.summary == "A summary."


def test_summary_defaults_to_empty_string() -> None:
    assert CompiledLesson(lesson=_lesson_entity()).summary == ""


def test_grade_band_and_duration_default_sensibly() -> None:
    lesson = CompiledLesson(lesson=_lesson_entity())

    assert lesson.grade_band == ""
    assert lesson.estimated_duration_minutes is None


def test_errors_and_warnings_split_by_severity() -> None:
    error = Diagnostic(severity=Severity.ERROR, code="x", message="missing concept")
    warning = Diagnostic(severity=Severity.WARNING, code="x", message="no scene")
    lesson = CompiledLesson(lesson=_lesson_entity(), diagnostics=(error, warning))

    assert lesson.errors == (error,)
    assert lesson.warnings == (warning,)


def test_success_is_false_when_any_error_present() -> None:
    error = Diagnostic(severity=Severity.ERROR, code="x", message="missing concept")
    lesson = CompiledLesson(lesson=_lesson_entity(), diagnostics=(error,))

    assert lesson.success is False


def test_success_is_true_with_only_warnings() -> None:
    warning = Diagnostic(severity=Severity.WARNING, code="x", message="no scene")
    lesson = CompiledLesson(lesson=_lesson_entity(), diagnostics=(warning,))

    assert lesson.success is True


def test_success_is_true_with_no_diagnostics() -> None:
    assert CompiledLesson(lesson=_lesson_entity()).success is True


# v0.43.0 -- "Lesson Content Generation": hand-authored content fields.


def test_hand_authored_fields_default_sensibly_when_absent() -> None:
    lesson = CompiledLesson(lesson=_lesson_entity())

    assert lesson.teacher_notes == ""
    assert lesson.worksheet_instructions == ""
    assert lesson.worksheet_items == ()
    assert lesson.practice_questions == ()
    assert lesson.challenge_problems == ()
    assert lesson.discussion_prompts == ()


def test_teacher_notes_and_worksheet_instructions_are_stripped() -> None:
    lesson = CompiledLesson(
        lesson=_lesson_entity(
            teacher_notes="  Watch for this misconception.\n",
            worksheet_instructions="  Answer each question.\n",
        )
    )

    assert lesson.teacher_notes == "Watch for this misconception."
    assert lesson.worksheet_instructions == "Answer each question."


def test_worksheet_items_and_discussion_prompts_are_read_as_tuples() -> None:
    lesson = CompiledLesson(
        lesson=_lesson_entity(
            worksheet_items=["Count the blocks.", "Draw a picture."],
            discussion_prompts=["Why does this matter?"],
        )
    )

    assert lesson.worksheet_items == ("Count the blocks.", "Draw a picture.")
    assert lesson.discussion_prompts == ("Why does this matter?",)


def test_practice_questions_and_challenge_problems_are_read_as_tuples_of_dicts() -> (
    None
):
    lesson = CompiledLesson(
        lesson=_lesson_entity(
            practice_questions=[{"question": "2 + 2?", "answer": "4"}],
            challenge_problems=[
                {"question": "10 - 7?", "hint": "Count back.", "answer": "3"}
            ],
        )
    )

    assert lesson.practice_questions == ({"question": "2 + 2?", "answer": "4"},)
    assert lesson.challenge_problems == (
        {"question": "10 - 7?", "hint": "Count back.", "answer": "3"},
    )
