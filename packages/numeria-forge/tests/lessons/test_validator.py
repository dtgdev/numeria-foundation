"""Tests for LessonValidator (v0.21.0 -- "Canon Validator").

Reuses `tests/lessons/conftest.py`'s fixture Canon (LESSON-1, fully
resolvable; LESSON-ORPHAN, missing everything) -- the same fixture
`test_resolver.py` already exercises `resolve_lesson` against
directly, since `LessonValidator` is a thin wrapper around exactly
that function and should agree with it diagnostic-for-diagnostic.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.domain.canon.validation import ValidationContext
from numeria_forge.lessons.validator import LessonValidator

from .conftest import knowledge_root


def test_fully_resolvable_lesson_produces_no_diagnostics(tmp_path: Path) -> None:
    root = knowledge_root(tmp_path)
    canon = CanonLoader().load(root)

    result = LessonValidator().validate(ValidationContext(canon=canon))

    lesson_diagnostics = [
        d for d in result.diagnostics if "LESSON-1'" in d.message or "'LESSON-1'" in d.message
    ]
    assert lesson_diagnostics == []


def test_orphan_lesson_produces_error_diagnostics(tmp_path: Path) -> None:
    root = knowledge_root(tmp_path)
    canon = CanonLoader().load(root)

    result = LessonValidator().validate(ValidationContext(canon=canon))

    orphan_diagnostics = [d for d in result.diagnostics if "LESSON-ORPHAN" in d.message]
    errors = [d for d in orphan_diagnostics if d.severity is Severity.ERROR]
    warnings = [d for d in orphan_diagnostics if d.severity is Severity.WARNING]

    assert len(errors) == 2  # missing concept + missing objective
    assert len(warnings) == 1  # missing scene -- advisory, not required
    assert all(d.code == "canon.lessons.orphan" for d in orphan_diagnostics)
    assert result.success is False


def test_missing_ontology_file_is_silently_skipped(tmp_path: Path) -> None:
    from numeria_forge.domain.canon.canon import Canon

    canon = Canon(root=tmp_path)  # no ontology/relationship-types.yaml written

    result = LessonValidator().validate(ValidationContext(canon=canon))

    assert result.success
    assert result.diagnostics == ()
