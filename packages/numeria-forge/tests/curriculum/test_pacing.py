from __future__ import annotations

from pathlib import Path

from numeria_forge.curriculum.pacing import build_pacing_schedule
from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.lessons.model import CompiledLesson


def _lesson(lesson_id: str, duration_minutes: int | None) -> CompiledLesson:
    data = {"name": lesson_id}
    if duration_minutes is not None:
        data["estimated_duration_minutes"] = duration_minutes

    entity = CanonEntity(
        id=lesson_id, type="Lesson", source_path=Path(f"{lesson_id}.yaml"), data=data,
    )
    return CompiledLesson(lesson=entity)


def test_lessons_fitting_one_week_stay_in_one_week() -> None:
    lessons = (_lesson("A", 50), _lesson("B", 50))

    schedule, diagnostics = build_pacing_schedule(lessons, weekly_minutes=150)

    assert len(schedule) == 1
    assert schedule[0].week_number == 1
    assert schedule[0].lesson_ids == ("A", "B")
    assert schedule[0].total_minutes == 100
    assert diagnostics == ()


def test_exceeding_weekly_minutes_starts_a_new_week() -> None:
    lessons = (_lesson("A", 100), _lesson("B", 100))

    schedule, _ = build_pacing_schedule(lessons, weekly_minutes=150)

    assert len(schedule) == 2
    assert schedule[0].lesson_ids == ("A",)
    assert schedule[0].total_minutes == 100
    assert schedule[1].week_number == 2
    assert schedule[1].lesson_ids == ("B",)
    assert schedule[1].total_minutes == 100


def test_lesson_longer_than_weekly_minutes_gets_its_own_week() -> None:
    lessons = (_lesson("A", 500),)

    schedule, _ = build_pacing_schedule(lessons, weekly_minutes=150)

    assert len(schedule) == 1
    assert schedule[0].total_minutes == 500


def test_missing_duration_is_treated_as_zero_and_warned() -> None:
    lessons = (_lesson("A", None), _lesson("B", 50))

    schedule, diagnostics = build_pacing_schedule(lessons, weekly_minutes=150)

    assert len(schedule) == 1
    assert schedule[0].total_minutes == 50
    assert len(diagnostics) == 1
    assert diagnostics[0].severity is Severity.WARNING
    assert diagnostics[0].code == "curriculum.pacing.missing-duration"


def test_empty_input_produces_no_weeks() -> None:
    schedule, diagnostics = build_pacing_schedule((), weekly_minutes=150)

    assert schedule == ()
    assert diagnostics == ()
