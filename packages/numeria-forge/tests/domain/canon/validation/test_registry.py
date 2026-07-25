"""v0.21.0 -- "Canon Validator" (initial pass) shipped 15 default
validators as a literal tuple; the "Canon Validator Registry" follow-up
replaced that tuple with `CanonValidatorRegistry` and promoted
`StoryValidator` (previously opt-in) into the default set too, making
16. v0.33.0 ("Validation Hardening") added four more --
`CrossReferenceIntegrityValidator`, `CrossBookConsistencyValidator`,
`CharacterLifecycleValidator`, `DuplicateConceptValidator` -- making
20. `create_default_canon_validators()` is kept as a thin,
backward-compatible wrapper -- these tests pin both the old contract
(still 100% working) and the new registry surface (categories,
descriptors, selective `active_pipeline`).

v0.48.0 ("Production Planning Canon") registered a 21st descriptor,
`ProductionPlanningValidator` -- but as opt-in (`default_enabled=
False`, see its own module docstring for why), so `EXPECTED_IDS` and
the "twenty" default-pipeline tests below are unaffected. Only tests
that inspect *every registered descriptor* regardless of
`default_enabled` (category partitioning, registration order) needed
updating -- see the comments at each.
"""

from __future__ import annotations

import pytest

from numeria_forge.domain.canon.validation.registry import (
    CanonValidatorRegistry,
    DuplicateValidatorIdError,
    ValidatorDescriptor,
    build_default_registry,
    create_default_canon_validators,
)

EXPECTED_IDS = {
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
    "canon.cross-reference-integrity",
    "canon.cross-book-consistency",
    "canon.semantics.dependency-cycle",
    "canon.semantics.orphaned-entity",
    "canon.semantics.invalid-learning-path",
    "canon.lessons.orphan",
    "canon.illustration.missing",
    "canon.semantics.story-structure",
    "canon.character-lifecycle",
    "canon.duplicate-concept",
}


def test_default_validators_are_exactly_the_expected_twenty() -> None:
    validators = create_default_canon_validators()

    assert len(validators) == 20
    assert {v.name for v in validators} == EXPECTED_IDS


def test_default_validators_have_no_duplicate_names() -> None:
    validators = create_default_canon_validators()
    names = [v.name for v in validators]

    assert len(names) == len(set(names))


def test_default_registry_descriptor_ids_match_validator_names() -> None:
    # Every descriptor's `id` must agree with the validator instance's
    # own `name` -- they're supposed to be the same string (see
    # descriptor.py's docstring for why `id` reuses `name` rather than
    # inventing a second identifier).
    registry = build_default_registry()

    for descriptor in registry.descriptors():
        assert descriptor.build().name == descriptor.id


def test_categories_partition_every_registered_descriptor() -> None:
    # `by_category()` returns every registered descriptor, not just
    # `default_enabled` ones -- so this counts 21 (the twenty default
    # validators plus v0.48.0's opt-in `ProductionPlanningValidator`,
    # itself in the "creative" category), not the 20-validator default
    # pipeline `test_default_validators_are_exactly_the_expected_twenty`
    # above pins.
    registry = build_default_registry()

    structural = registry.by_category("structural")
    educational = registry.by_category("educational")
    creative = registry.by_category("creative")

    assert len(structural) == 12
    assert len(educational) == 4
    assert len(creative) == 5
    assert len(structural) + len(educational) + len(creative) == 21


def test_story_validator_is_now_default_enabled() -> None:
    registry = build_default_registry()

    descriptor = registry.get("canon.semantics.story-structure")

    assert descriptor is not None
    assert descriptor.default_enabled is True
    assert descriptor.category == "creative"


def test_active_pipeline_preserves_registration_order() -> None:
    registry = build_default_registry()

    pipeline = registry.active_pipeline()
    # Only `default_enabled` descriptors ever reach `active_pipeline()`
    # -- v0.48.0's opt-in `ProductionPlanningValidator` is registered
    # but excluded from this comparison for the same reason it's
    # excluded from `pipeline` itself.
    registration_order = [d.id for d in registry.descriptors() if d.default_enabled]

    assert [v.name for v in pipeline] == registration_order


def test_active_pipeline_exclude() -> None:
    registry = build_default_registry()

    pipeline = registry.active_pipeline(
        exclude=frozenset({"canon.semantics.story-structure"})
    )

    assert "canon.semantics.story-structure" not in {v.name for v in pipeline}
    assert len(pipeline) == 19


def test_active_pipeline_include_adds_a_non_default_validator() -> None:
    registry = CanonValidatorRegistry().register(
        ValidatorDescriptor(
            id="test.opt-in",
            name="Opt-in Test Validator",
            category="structural",
            factory=lambda: _StubValidator("test.opt-in"),
            default_enabled=False,
        )
    )

    without_include = registry.active_pipeline()
    with_include = registry.active_pipeline(include=frozenset({"test.opt-in"}))

    assert without_include == ()
    assert [v.name for v in with_include] == ["test.opt-in"]


def test_register_rejects_a_duplicate_id() -> None:
    registry = CanonValidatorRegistry().register(
        ValidatorDescriptor(
            id="dup",
            name="First",
            category="structural",
            factory=lambda: _StubValidator("dup"),
        )
    )

    with pytest.raises(DuplicateValidatorIdError):
        registry.register(
            ValidatorDescriptor(
                id="dup",
                name="Second",
                category="structural",
                factory=lambda: _StubValidator("dup"),
            )
        )


def test_dependencies_reorder_the_pipeline() -> None:
    registry = (
        CanonValidatorRegistry()
        .register(
            ValidatorDescriptor(
                id="b",
                name="B",
                category="structural",
                factory=lambda: _StubValidator("b"),
                dependencies=("a",),
            )
        )
        .register(
            ValidatorDescriptor(
                id="a",
                name="A",
                category="structural",
                factory=lambda: _StubValidator("a"),
            )
        )
    )

    # Registered b-then-a, but b depends on a -- a must still come first.
    pipeline = registry.active_pipeline()

    assert [v.name for v in pipeline] == ["a", "b"]


class _StubValidator:
    def __init__(self, name: str) -> None:
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    def validate(self, context):  # pragma: no cover -- not exercised here
        raise NotImplementedError
