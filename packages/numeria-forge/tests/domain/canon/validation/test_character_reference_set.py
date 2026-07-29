from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.character_reference_set import (
    DUPLICATE_ROLE_CODE,
    INVALID_ACTIVE_CODE,
    INVALID_ROLE_CODE,
    MISSING_NAME_CODE,
    MISSING_REQUIRED_ROLE_CODE,
    MULTIPLE_ACTIVE_CODE,
    ORPHANED_REFERENCE_CODE,
    UNPUBLISHED_REFERENCE_CODE,
    CharacterReferenceSetValidator,
)

from .conftest import context_for, make_entity


def _published_take(
    canon: Canon,
    take_id: str = "NUM-ARTTAKE-000001",
    *,
    published: bool = True,
) -> None:
    canon.entities[take_id] = make_entity(
        take_id,
        "ArtworkTake",
        f"knowledge/artwork-takes/{take_id}/entity.yaml",
        name="Detective Derivative -- Turnaround (Front) -- Take 1",
        status="CANON",
        published=published,
        image={"path": "image.png", "checksum": "deadbeef"},
    )


def _reference_set(
    canon: Canon,
    reference_set_id: str = "NUM-CHARREF-000001",
    *,
    character_id: str = "NUM-CHR-000001",
    status: str = "CANON",
    is_active: bool = True,
    references: list[dict] | None = None,
) -> None:
    canon.entities[reference_set_id] = make_entity(
        reference_set_id,
        "CharacterReferenceSet",
        f"knowledge/character-reference-sets/{reference_set_id}/entity.yaml",
        name="Detective Derivative -- Canon Reference Set",
        status=status,
        character={"id": character_id},
        is_active=is_active,
        references=references
        if references is not None
        else [{"role": "front_portrait", "artwork_take_id": "NUM-ARTTAKE-000001"}],
    )


def test_valid_reference_set_produces_no_diagnostics(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon)
    _reference_set(canon)

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_missing_name_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon)
    _reference_set(canon)
    canon.entities["NUM-CHARREF-000001"].data["name"] = ""

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert MISSING_NAME_CODE in codes
    assert all(d.severity == Severity.WARNING for d in result.diagnostics)


def test_invalid_active_type_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon)
    _reference_set(canon)
    canon.entities["NUM-CHARREF-000001"].data["is_active"] = "yes"

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_ACTIVE_CODE in codes


def test_active_on_non_canon_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon)
    _reference_set(canon, status="DRAFT")

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_ACTIVE_CODE in codes


def test_multiple_active_for_same_character_warns_twice(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon)
    _reference_set(canon, "NUM-CHARREF-000001")
    _reference_set(canon, "NUM-CHARREF-000002")

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = [d.code for d in result.diagnostics if d.code == MULTIPLE_ACTIVE_CODE]
    assert len(codes) == 2


def test_multiple_active_for_different_characters_does_not_warn(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon)
    _reference_set(canon, "NUM-CHARREF-000001", character_id="NUM-CHR-000001")
    _reference_set(canon, "NUM-CHARREF-000002", character_id="NUM-CHR-000002")

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert MULTIPLE_ACTIVE_CODE not in codes


def test_duplicate_role_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon)
    _reference_set(
        canon,
        references=[
            {"role": "front_portrait", "artwork_take_id": "NUM-ARTTAKE-000001"},
            {"role": "front_portrait", "artwork_take_id": "NUM-ARTTAKE-000001"},
        ],
    )

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert DUPLICATE_ROLE_CODE in codes


def test_unrecognized_role_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon)
    _reference_set(
        canon,
        references=[{"role": "hairstyle_closeup", "artwork_take_id": "NUM-ARTTAKE-000001"}],
    )

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_ROLE_CODE in codes
    # Not `front_portrait` any more -- the required role is now absent too.
    assert MISSING_REQUIRED_ROLE_CODE in codes


def test_unpublished_reference_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon, published=False)
    _reference_set(canon)

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert UNPUBLISHED_REFERENCE_CODE in codes


def test_orphaned_reference_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _reference_set(
        canon,
        references=[{"role": "front_portrait", "artwork_take_id": "NUM-ARTTAKE-999999"}],
    )

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert ORPHANED_REFERENCE_CODE in codes


def test_missing_required_role_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _published_take(canon)
    _reference_set(
        canon,
        references=[{"role": "profile", "artwork_take_id": "NUM-ARTTAKE-000001"}],
    )

    result = CharacterReferenceSetValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert MISSING_REQUIRED_ROLE_CODE in codes
