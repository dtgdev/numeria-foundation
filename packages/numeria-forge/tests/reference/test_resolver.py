from __future__ import annotations

from pathlib import Path

import pytest

from numeria_forge.reference import (
    ReferenceResolutionError,
    find_active_reference_set_for_character,
    resolve_character_reference_set,
)
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity


def _entity(entity_id: str, entity_type: str, source_path: str, **data) -> CanonEntity:
    return CanonEntity(id=entity_id, type=entity_type, source_path=Path(source_path), data=data)


def _published_take(
    take_id: str = "NUM-ARTTAKE-000001",
    *,
    checksum: str = "abc123",
    published: bool = True,
) -> CanonEntity:
    return _entity(
        take_id,
        "ArtworkTake",
        f"knowledge/artwork-takes/{take_id}/entity.yaml",
        name="Detective Derivative -- Turnaround (Front) -- Take 1",
        status="CANON",
        published=published,
        approval_status="approved" if published else "pending",
        image={"path": "image.png", "checksum": checksum},
    )


def _reference_set(
    reference_set_id: str = "NUM-CHARREF-000001",
    *,
    character_id: str = "NUM-CHR-000001",
    status: str = "CANON",
    references: list[dict] | None = None,
) -> CanonEntity:
    return _entity(
        reference_set_id,
        "CharacterReferenceSet",
        f"knowledge/character-reference-sets/{reference_set_id}/entity.yaml",
        name="Detective Derivative -- Canon Reference Set",
        status=status,
        character={"id": character_id},
        is_active=True,
        references=references
        if references is not None
        else [{"role": "front_portrait", "artwork_take_id": "NUM-ARTTAKE-000001"}],
    )


def test_resolve_character_reference_set_normalizes_every_reference(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTTAKE-000001"] = _published_take(checksum="deadbeef")
    canon.entities["NUM-CHARREF-000001"] = _reference_set()

    resolved = resolve_character_reference_set("NUM-CHARREF-000001", canon=canon)

    assert resolved.reference_set_id == "NUM-CHARREF-000001"
    assert resolved.character_id == "NUM-CHR-000001"
    assert len(resolved.references) == 1
    reference = resolved.references[0]
    assert reference.role == "front_portrait"
    assert reference.artwork_take_id == "NUM-ARTTAKE-000001"
    assert reference.checksum == "deadbeef"
    assert reference.image_path.endswith("image.png")


def test_resolve_character_reference_set_unknown_id_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    with pytest.raises(ReferenceResolutionError):
        resolve_character_reference_set("NUM-CHARREF-999999", canon=canon)


def test_resolve_character_reference_set_wrong_type_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CHARREF-000001"] = _entity(
        "NUM-CHARREF-000001",
        "Character",
        "knowledge/characters/NUM-CHARREF-000001/entity.yaml",
        name="Not a Reference Set",
        status="CANON",
    )

    with pytest.raises(ReferenceResolutionError):
        resolve_character_reference_set("NUM-CHARREF-000001", canon=canon)


def test_resolve_character_reference_set_non_canon_status_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTTAKE-000001"] = _published_take()
    canon.entities["NUM-CHARREF-000001"] = _reference_set(status="DRAFT")

    with pytest.raises(ReferenceResolutionError):
        resolve_character_reference_set("NUM-CHARREF-000001", canon=canon)


def test_resolve_character_reference_set_no_character_pointer_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTTAKE-000001"] = _published_take()
    entity = _reference_set()
    entity.data["character"] = {}
    canon.entities["NUM-CHARREF-000001"] = entity

    with pytest.raises(ReferenceResolutionError):
        resolve_character_reference_set("NUM-CHARREF-000001", canon=canon)


def test_resolve_character_reference_set_empty_references_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CHARREF-000001"] = _reference_set(references=[])

    with pytest.raises(ReferenceResolutionError):
        resolve_character_reference_set("NUM-CHARREF-000001", canon=canon)


def test_resolve_character_reference_set_missing_role_or_take_id_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CHARREF-000001"] = _reference_set(
        references=[{"role": "", "artwork_take_id": "NUM-ARTTAKE-000001"}]
    )

    with pytest.raises(ReferenceResolutionError):
        resolve_character_reference_set("NUM-CHARREF-000001", canon=canon)


def test_resolve_character_reference_set_nonexistent_take_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CHARREF-000001"] = _reference_set(
        references=[{"role": "front_portrait", "artwork_take_id": "NUM-ARTTAKE-999999"}]
    )

    with pytest.raises(ReferenceResolutionError):
        resolve_character_reference_set("NUM-CHARREF-000001", canon=canon)


def test_resolve_character_reference_set_unpublished_take_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTTAKE-000001"] = _published_take(published=False)
    canon.entities["NUM-CHARREF-000001"] = _reference_set()

    with pytest.raises(ReferenceResolutionError, match="not published"):
        resolve_character_reference_set("NUM-CHARREF-000001", canon=canon)


def test_resolve_character_reference_set_missing_checksum_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTTAKE-000001"] = _published_take(checksum="")
    canon.entities["NUM-CHARREF-000001"] = _reference_set()

    with pytest.raises(ReferenceResolutionError, match="checksum"):
        resolve_character_reference_set("NUM-CHARREF-000001", canon=canon)


def test_find_active_reference_set_for_character_single_match(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTTAKE-000001"] = _published_take()
    canon.entities["NUM-CHARREF-000001"] = _reference_set()

    assert (
        find_active_reference_set_for_character("NUM-CHR-000001", canon=canon)
        == "NUM-CHARREF-000001"
    )


def test_find_active_reference_set_for_character_zero_matches_returns_none(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTTAKE-000001"] = _published_take()
    canon.entities["NUM-CHARREF-000001"] = _reference_set(character_id="NUM-CHR-000002")

    assert find_active_reference_set_for_character("NUM-CHR-000001", canon=canon) is None


def test_find_active_reference_set_for_character_ambiguous_returns_none(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTTAKE-000001"] = _published_take()
    canon.entities["NUM-CHARREF-000001"] = _reference_set("NUM-CHARREF-000001")
    canon.entities["NUM-CHARREF-000002"] = _reference_set("NUM-CHARREF-000002")

    assert find_active_reference_set_for_character("NUM-CHR-000001", canon=canon) is None


def test_find_active_reference_set_for_character_inactive_is_ignored(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTTAKE-000001"] = _published_take()
    entity = _reference_set()
    entity.data["is_active"] = False
    canon.entities["NUM-CHARREF-000001"] = entity

    assert find_active_reference_set_for_character("NUM-CHR-000001", canon=canon) is None
