from pathlib import Path

from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation import (
    CanonSeverity,
    DuplicateConceptValidator,
)

from .conftest import context_for, make_entity


def test_distinct_concepts_pass(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-CON-000001"] = make_entity(
        "NUM-CON-000001",
        "Concept",
        "knowledge/concepts/x/entity.yaml",
        name="Limit",
        summary="A limit describes the value a sequence approaches.",
    )
    canon.entities["NUM-CON-000002"] = make_entity(
        "NUM-CON-000002",
        "Concept",
        "knowledge/concepts/y/entity.yaml",
        name="Integral",
        summary="An integral accumulates infinitesimal quantities into a total.",
    )

    assert DuplicateConceptValidator().validate(context_for(canon)).diagnostics == ()


def test_exact_name_collision_is_an_error(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-CON-000001"] = make_entity(
        "NUM-CON-000001", "Concept", "knowledge/concepts/x/entity.yaml", name="Function"
    )
    canon.entities["NUM-CON-000002"] = make_entity(
        "NUM-CON-000002", "Concept", "knowledge/concepts/y/entity.yaml", name="  function  "
    )

    diagnostics = DuplicateConceptValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert diagnostics[0].severity is CanonSeverity.ERROR
    assert "same name" in diagnostics[0].message


def test_near_duplicate_text_is_a_warning(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    shared_text = (
        "A function describes a dependable relationship between inputs "
        "and outputs. Every valid input maps to exactly one output."
    )

    canon.entities["NUM-CON-000001"] = make_entity(
        "NUM-CON-000001",
        "Concept",
        "knowledge/concepts/x/entity.yaml",
        name="Function",
        summary=shared_text,
    )
    canon.entities["NUM-CON-000002"] = make_entity(
        "NUM-CON-000002",
        "Concept",
        "knowledge/concepts/y/entity.yaml",
        name="Mapping",
        summary=shared_text,
    )

    diagnostics = DuplicateConceptValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert diagnostics[0].severity is CanonSeverity.WARNING
    assert "word overlap" in diagnostics[0].message


def test_concepts_missing_a_name_or_text_are_skipped_not_crashed_on(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-CON-000001"] = make_entity(
        "NUM-CON-000001", "Concept", "knowledge/concepts/x/entity.yaml"
    )
    canon.entities["NUM-CON-000002"] = make_entity(
        "NUM-CON-000002", "Concept", "knowledge/concepts/y/entity.yaml"
    )

    assert DuplicateConceptValidator().validate(context_for(canon)).diagnostics == ()


def test_non_concept_entities_are_ignored(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001", "Character", "knowledge/characters/x/entity.yaml", name="Function"
    )
    canon.entities["NUM-CON-000001"] = make_entity(
        "NUM-CON-000001", "Concept", "knowledge/concepts/x/entity.yaml", name="Function"
    )

    assert DuplicateConceptValidator().validate(context_for(canon)).diagnostics == ()
