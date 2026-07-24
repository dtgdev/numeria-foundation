from pathlib import Path

from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation import (
    CanonSeverity,
    CrossBookConsistencyValidator,
)

from .conftest import context_for, make_entity


def _book(tmp_path: Path, **data) -> None:
    return make_entity("NUM-BOOK-000001", "Book", "knowledge/books/x/entity.yaml", **data)


def test_declared_character_actually_used_passes(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001",
        "Book",
        "knowledge/books/x/entity.yaml",
        primary_characters=["NUM-CHR-000001"],
        primary_location=["NUM-LOC-000001"],
    )
    canon.entities["NUM-SCN-000001"] = make_entity(
        "NUM-SCN-000001",
        "Scene",
        "knowledge/scenes/x/entity.yaml",
        book={"id": "NUM-BOOK-000001"},
        participants=["NUM-CHR-000001"],
        location={"id": "NUM-LOC-000001"},
    )

    assert CrossBookConsistencyValidator().validate(context_for(canon)).diagnostics == ()


def test_declared_character_never_used_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001",
        "Book",
        "knowledge/books/x/entity.yaml",
        primary_characters=["NUM-CHR-000001", "NUM-CHR-000002"],
    )
    canon.entities["NUM-SCN-000001"] = make_entity(
        "NUM-SCN-000001",
        "Scene",
        "knowledge/scenes/x/entity.yaml",
        book={"id": "NUM-BOOK-000001"},
        participants=["NUM-CHR-000001"],
    )

    diagnostics = CrossBookConsistencyValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert diagnostics[0].severity is CanonSeverity.WARNING
    assert "NUM-CHR-000002" in diagnostics[0].message


def test_declared_location_never_used_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001",
        "Book",
        "knowledge/books/x/entity.yaml",
        primary_location=["NUM-LOC-000001"],
    )
    canon.entities["NUM-SCN-000001"] = make_entity(
        "NUM-SCN-000001",
        "Scene",
        "knowledge/scenes/x/entity.yaml",
        book={"id": "NUM-BOOK-000001"},
        location={"id": "NUM-LOC-999999"},
    )

    diagnostics = CrossBookConsistencyValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert "NUM-LOC-000001" in diagnostics[0].message


def test_scenes_belonging_to_a_different_book_are_not_counted(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001",
        "Book",
        "knowledge/books/x/entity.yaml",
        primary_characters=["NUM-CHR-000001"],
    )
    canon.entities["NUM-BOOK-000002"] = make_entity(
        "NUM-BOOK-000002", "Book", "knowledge/books/y/entity.yaml"
    )
    canon.entities["NUM-SCN-000001"] = make_entity(
        "NUM-SCN-000001",
        "Scene",
        "knowledge/scenes/x/entity.yaml",
        book={"id": "NUM-BOOK-000002"},  # a different book
        participants=["NUM-CHR-000001"],
    )

    diagnostics = CrossBookConsistencyValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert "NUM-CHR-000001" in diagnostics[0].message


def test_book_with_no_declarations_and_no_scenes_passes(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001", "Book", "knowledge/books/x/entity.yaml"
    )

    assert CrossBookConsistencyValidator().validate(context_for(canon)).diagnostics == ()
