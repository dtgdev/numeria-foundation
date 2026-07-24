from pathlib import Path

from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation import (
    CanonSeverity,
    CharacterLifecycleValidator,
)

from .conftest import context_for, make_entity


def test_reciprocated_first_appearance_passes(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001",
        "Book",
        "knowledge/books/x/entity.yaml",
        primary_characters=["NUM-CHR-000001"],
    )
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/x/entity.yaml",
        first_appearance={"work_id": "NUM-BOOK-000001"},
    )

    assert CharacterLifecycleValidator().validate(context_for(canon)).diagnostics == ()


def test_unreciprocated_first_appearance_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001", "Book", "knowledge/books/x/entity.yaml", primary_characters=[]
    )
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/x/entity.yaml",
        first_appearance={"work_id": "NUM-BOOK-000001"},
    )

    diagnostics = CharacterLifecycleValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert diagnostics[0].severity is CanonSeverity.WARNING
    assert "NUM-CHR-000001" in diagnostics[0].message
    assert "NUM-BOOK-000001" in diagnostics[0].message


def test_first_appearance_pointing_at_a_nonexistent_book_is_not_this_validators_concern(
    tmp_path: Path,
) -> None:
    """CrossReferenceIntegrityValidator's job, not this one's --
    reciprocity is meaningless to check against a Book that doesn't
    exist."""

    canon = Canon(root=tmp_path)

    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/x/entity.yaml",
        first_appearance={"work_id": "NUM-BOOK-999999"},
    )

    assert CharacterLifecycleValidator().validate(context_for(canon)).diagnostics == ()


def test_legacy_project_shaped_first_appearance_is_skipped(tmp_path: Path) -> None:
    """The real NUM-CHR-000001 legacy shape: `firstAppearance: {project:
    "..."}` names a project, not a Book -- has no `work_id` key at
    all, so nothing to check."""

    canon = Canon(root=tmp_path)

    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/x/entity.yaml",
        firstAppearance={"project": "Project Lantern"},
    )

    assert CharacterLifecycleValidator().validate(context_for(canon)).diagnostics == ()


def test_character_with_no_first_appearance_is_skipped(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001", "Character", "knowledge/characters/x/entity.yaml"
    )

    assert CharacterLifecycleValidator().validate(context_for(canon)).diagnostics == ()
