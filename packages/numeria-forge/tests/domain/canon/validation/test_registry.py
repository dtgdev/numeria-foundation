"""v0.21.0 -- "Canon Validator": the default validator set grew from
10 to 15 (five structural/business-rule validators unchanged, plus
DependencyGraphValidator and OrphanedEntityValidator promoted from
opt-in, plus three new: LearningPathValidator, LessonValidator,
IllustrationValidator). This test exists so a future accidental
removal (or duplicate addition) of any of them is caught immediately,
rather than only showing up as a silent gap in `forge validate`
coverage.
"""

from __future__ import annotations

from numeria_forge.domain.canon.validation.registry import (
    create_default_canon_validators,
)

EXPECTED_NAMES = {
    "canon.load-integrity",
    "canon.duplicate-id",
    "canon.schema",
    "canon.identity",
    "canon.law-1-identity-agreement",
    "canon.duplicate-slug",
    "canon.law-3-id-only-references",
    "canon.relationships",
    "canon.business-rules",
    "canon.semantic",
    "canon.semantics.dependency-cycle",
    "canon.semantics.orphaned-entity",
    "canon.semantics.invalid-learning-path",
    "canon.lessons.orphan",
    "canon.illustration.missing",
}


def test_default_validators_are_exactly_the_expected_fifteen() -> None:
    validators = create_default_canon_validators()

    assert len(validators) == 15
    assert {v.name for v in validators} == EXPECTED_NAMES


def test_default_validators_have_no_duplicate_names() -> None:
    validators = create_default_canon_validators()
    names = [v.name for v in validators]

    assert len(names) == len(set(names))
