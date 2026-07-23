"""Curriculum Compiler, scoped core (v0.22.0).

Answers "what should students learn, when, in what order" for one
grade band at a time -- `CurriculumPlanner.plan()` -> `CurriculumPlan`.
See `docs/architecture/CURRICULUM_COMPILER.md` for the full design and
the v0.22 gap analysis behind what's deliberately not here yet
(standards mapping, differentiation, rubrics, Units, exports/).
"""

from __future__ import annotations

from numeria_forge.curriculum.grade_bands import (
    GradeBand,
    GradeBandCatalog,
    GradeBandCatalogError,
    load_grade_bands,
)
from numeria_forge.curriculum.model import CurriculumPlan, WeekPlan
from numeria_forge.curriculum.pacing import DEFAULT_WEEKLY_MINUTES, build_pacing_schedule
from numeria_forge.curriculum.planner import CurriculumPlanner
from numeria_forge.curriculum.sequencing import sequence_lessons

__all__ = [
    "GradeBand",
    "GradeBandCatalog",
    "GradeBandCatalogError",
    "load_grade_bands",
    "CurriculumPlan",
    "WeekPlan",
    "DEFAULT_WEEKLY_MINUTES",
    "build_pacing_schedule",
    "CurriculumPlanner",
    "sequence_lessons",
]
