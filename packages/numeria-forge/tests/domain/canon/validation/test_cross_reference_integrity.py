from pathlib import Path

from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation import (
    CanonSeverity,
    CrossReferenceIntegrityValidator,
)

from .conftest import context_for, make_entity


def test_dangling_bare_id_reference_fails(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/x/entity.yaml",
        first_appearance={"work_id": "NUM-BOOK-999999"},
    )

    diagnostics = CrossReferenceIntegrityValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert diagnostics[0].severity is CanonSeverity.ERROR
    assert "NUM-BOOK-999999" in diagnostics[0].message
    assert "does not exist" in diagnostics[0].message


def test_resolving_bare_id_reference_passes(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001", "Book", "knowledge/books/x/entity.yaml"
    )
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/x/entity.yaml",
        first_appearance={"work_id": "NUM-BOOK-000001"},
    )

    assert (
        CrossReferenceIntegrityValidator().validate(context_for(canon)).diagnostics == ()
    )


def test_reference_resolving_to_wrong_type_fails(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    # A self-inconsistent entity: its id's own prefix (NUM-ART)
    # promises an Artifact, but its `type` field says Character --
    # data corruption this validator should catch the moment anything
    # references it.
    canon.entities["NUM-ART-000001"] = make_entity(
        "NUM-ART-000001", "Character", "knowledge/artifacts/x/entity.yaml"
    )
    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001",
        "Book",
        "knowledge/books/x/entity.yaml",
        primary_artifacts=["NUM-ART-000001"],
    )

    diagnostics = CrossReferenceIntegrityValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert diagnostics[0].severity is CanonSeverity.ERROR
    assert "as if it were a Artifact" in diagnostics[0].message
    assert "it is a Character" in diagnostics[0].message


def test_ids_inside_lists_are_checked(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-BOOK-000001"] = make_entity(
        "NUM-BOOK-000001",
        "Book",
        "knowledge/books/x/entity.yaml",
        primary_characters=["NUM-CHR-000001", "NUM-CHR-999999"],
    )
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001", "Character", "knowledge/characters/x/entity.yaml"
    )

    diagnostics = CrossReferenceIntegrityValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert "NUM-CHR-999999" in diagnostics[0].message


def test_entitys_own_top_level_id_is_not_treated_as_a_reference(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    entity = make_entity("NUM-CHR-000001", "Character", "knowledge/characters/x/entity.yaml")
    # `make_entity` doesn't put `id` into `.data` by default, so
    # simulate a real entity.yaml where `id` is also a top-level data
    # key equal to the entity's own id (as every real one is).
    entity.data["id"] = "NUM-CHR-000001"
    canon.entities["NUM-CHR-000001"] = entity

    assert (
        CrossReferenceIntegrityValidator().validate(context_for(canon)).diagnostics == ()
    )


def test_self_reference_that_resolves_is_not_flagged(tmp_path: Path) -> None:
    """A real, observed oddity in the Canon: NUM-CON-000001 declares
    `represents.concept: NUM-CON-000001` (itself). It resolves (the
    entity exists), so it is not a broken reference -- this validator
    only checks existence + type, not "is this a sensible reference"."""

    canon = Canon(root=tmp_path)

    canon.entities["NUM-CON-000001"] = make_entity(
        "NUM-CON-000001",
        "Concept",
        "knowledge/concepts/x/entity.yaml",
        represents={"concept": "NUM-CON-000001"},
    )

    assert (
        CrossReferenceIntegrityValidator().validate(context_for(canon)).diagnostics == ()
    )


def test_prose_mentioning_an_id_inline_is_not_flagged(tmp_path: Path) -> None:
    """Only a field value that IS, in its entirety, an ID token is
    treated as a reference -- a sentence that merely mentions one must
    not trigger a false positive."""

    canon = Canon(root=tmp_path)

    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/x/entity.yaml",
        summary="See NUM-BOOK-999999 for more detail.",
    )

    assert (
        CrossReferenceIntegrityValidator().validate(context_for(canon)).diagnostics == ()
    )
