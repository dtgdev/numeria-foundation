"""Convert a sequenced list of Lessons into a week-by-week schedule
(v0.22.0).

Greedy bin-packing, not a scheduling solver: walk the already-sequenced
Lessons in order, accumulate `estimated_duration_minutes` into the
current week, and start a new week once adding the next Lesson would
exceed `weekly_minutes`. Lessons are never split across weeks -- the
real Canon has no notion of a Lesson decomposed into sub-sessions
(no such field, no such relationship), so a Lesson longer than
`weekly_minutes` gets its own, over-full week rather than being
guessed at how to divide.

`DEFAULT_WEEKLY_MINUTES = 225` (45 minutes x 5 instructional days) is
a documented default, not a canonical fact -- nothing in the real
Canon states an official instructional-minutes-per-week figure (no
`knowledge/curriculum/` file declares one), so `CurriculumPlanner`
accepts an override rather than treating this constant as authoritative.
"""

from __future__ import annotations

from numeria_forge.curriculum.model import WeekPlan
from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.lessons.model import CompiledLesson

DEFAULT_WEEKLY_MINUTES = 225

_DIAGNOSTIC_CODE = "curriculum.pacing.missing-duration"


def build_pacing_schedule(
    lessons: tuple[CompiledLesson, ...],
    weekly_minutes: int,
) -> tuple[tuple[WeekPlan, ...], tuple[Diagnostic, ...]]:
    """Bin `lessons` (already in instructional order) into weeks of at
    most `weekly_minutes` each.

    A Lesson missing `estimated_duration_minutes` is still scheduled
    (excluding it would silently drop instructional content from the
    plan) but contributes 0 minutes to the pacing total and produces a
    WARNING diagnostic -- the schedule is not silently wrong, it's
    visibly incomplete for that one Lesson.
    """

    diagnostics: list[Diagnostic] = []
    weeks: list[WeekPlan] = []

    current_lesson_ids: list[str] = []
    current_minutes = 0
    week_number = 1

    def flush() -> None:
        nonlocal current_lesson_ids, current_minutes, week_number

        if not current_lesson_ids:
            return

        weeks.append(
            WeekPlan(
                week_number=week_number,
                lesson_ids=tuple(current_lesson_ids),
                total_minutes=current_minutes,
            )
        )
        week_number += 1
        current_lesson_ids = []
        current_minutes = 0

    for lesson in lessons:
        duration = lesson.estimated_duration_minutes

        if duration is None:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.WARNING,
                    code=_DIAGNOSTIC_CODE,
                    message=(
                        f"Lesson '{lesson.id}' has no estimated_duration_minutes "
                        "-- scheduled, but contributes 0 minutes to pacing."
                    ),
                    location=lesson.lesson.source_path,
                )
            )
            duration = 0

        if current_lesson_ids and current_minutes + duration > weekly_minutes:
            flush()

        current_lesson_ids.append(lesson.id)
        current_minutes += duration

    flush()

    return tuple(weeks), tuple(diagnostics)
