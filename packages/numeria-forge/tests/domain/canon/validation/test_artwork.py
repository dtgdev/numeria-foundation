from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.artwork import (
    PORTRAIT_AMBIGUOUS_CODE,
    PORTRAIT_APPROVAL_CODE,
    ArtworkValidator,
)

from .conftest import context_for, make_entity


def _character(canon: Canon, character_id: str = "NUM-CHR-000001") -> None:
    canon.entities[character_id] = make_entity(
        character_id,
        "Character",
        f"knowledge/characters/{character_id}/entity.yaml",
        name="Detective Derivative",
    )


def _has_artwork_relationship(
    canon: Canon,
    rel_id: str,
    character_id: str,
    artwork_id: str,
) -> None:
    canon.entities[rel_id] = make_entity(
        rel_id,
        "HAS_ARTWORK",
        f"knowledge/relationships/{rel_id}/entity.yaml",
        source={"id": character_id, "type": "Character", "name": "A Character"},
        target={"id": artwork_id, "type": "Artwork", "name": "An Artwork"},
    )


def test_artwork_with_has_artwork_relationship_produces_no_diagnostics(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)
    canon.entities["NUM-ARTWORK-000001"] = make_entity(
        "NUM-ARTWORK-000001",
        "Artwork",
        "knowledge/artwork/NUM-ARTWORK-000001/entity.yaml",
        name="Turnaround",
        character={"id": "NUM-CHR-000001"},
        category="turnaround",
        approval_status="draft",
    )
    _has_artwork_relationship(canon, "NUM-REL-000001", "NUM-CHR-000001", "NUM-ARTWORK-000001")

    result = ArtworkValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_artwork_with_no_has_artwork_relationship_is_a_warning(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)
    canon.entities["NUM-ARTWORK-000001"] = make_entity(
        "NUM-ARTWORK-000001",
        "Artwork",
        "knowledge/artwork/NUM-ARTWORK-000001/entity.yaml",
        name="Turnaround",
        character={"id": "NUM-CHR-000001"},
        category="turnaround",
        approval_status="draft",
    )
    # No HAS_ARTWORK relationship entity authored -- the `character`
    # field is a pointer with no graph edge behind it.

    result = ArtworkValidator().validate(context_for(canon))

    assert result.success is True  # WARNING, not ERROR
    assert len(result.diagnostics) == 1
    diagnostic = result.diagnostics[0]
    assert diagnostic.severity is Severity.WARNING
    assert diagnostic.code == "canon.artwork.orphaned"
    assert "NUM-ARTWORK-000001" in diagnostic.message
    assert "HAS_ARTWORK" in diagnostic.message


def test_draft_portrait_slot_is_flagged_unapproved(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)
    canon.entities["NUM-ARTWORK-000001"] = make_entity(
        "NUM-ARTWORK-000001",
        "Artwork",
        "knowledge/artwork/NUM-ARTWORK-000001/entity.yaml",
        name="Turnaround",
        character={"id": "NUM-CHR-000001"},
        category="turnaround",
        approval_status="draft",
        portrait_slot=True,
    )
    _has_artwork_relationship(canon, "NUM-REL-000001", "NUM-CHR-000001", "NUM-ARTWORK-000001")

    result = ArtworkValidator().validate(context_for(canon))

    assert len(result.diagnostics) == 1
    diagnostic = result.diagnostics[0]
    assert diagnostic.code == PORTRAIT_APPROVAL_CODE
    assert "NUM-ARTWORK-000001" in diagnostic.message


def test_approved_portrait_slot_produces_no_diagnostics(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)
    canon.entities["NUM-ARTWORK-000001"] = make_entity(
        "NUM-ARTWORK-000001",
        "Artwork",
        "knowledge/artwork/NUM-ARTWORK-000001/entity.yaml",
        name="Turnaround",
        character={"id": "NUM-CHR-000001"},
        category="turnaround",
        approval_status="approved",
        portrait_slot=True,
    )
    _has_artwork_relationship(canon, "NUM-REL-000001", "NUM-CHR-000001", "NUM-ARTWORK-000001")

    result = ArtworkValidator().validate(context_for(canon))

    assert result.diagnostics == ()


def test_two_approved_portraits_for_same_character_is_ambiguous(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)
    canon.entities["NUM-ARTWORK-000001"] = make_entity(
        "NUM-ARTWORK-000001",
        "Artwork",
        "knowledge/artwork/NUM-ARTWORK-000001/entity.yaml",
        name="Turnaround",
        character={"id": "NUM-CHR-000001"},
        category="turnaround",
        approval_status="approved",
        portrait_slot=True,
    )
    canon.entities["NUM-ARTWORK-000002"] = make_entity(
        "NUM-ARTWORK-000002",
        "Artwork",
        "knowledge/artwork/NUM-ARTWORK-000002/entity.yaml",
        name="Costume",
        character={"id": "NUM-CHR-000001"},
        category="costume",
        approval_status="approved",
        portrait_slot=True,
    )
    _has_artwork_relationship(canon, "NUM-REL-000001", "NUM-CHR-000001", "NUM-ARTWORK-000001")
    _has_artwork_relationship(canon, "NUM-REL-000002", "NUM-CHR-000001", "NUM-ARTWORK-000002")

    result = ArtworkValidator().validate(context_for(canon))

    ambiguous = [d for d in result.diagnostics if d.code == PORTRAIT_AMBIGUOUS_CODE]
    assert len(ambiguous) == 1
    assert "NUM-CHR-000001" in ambiguous[0].message
    assert "NUM-ARTWORK-000001" in ambiguous[0].message
    assert "NUM-ARTWORK-000002" in ambiguous[0].message


def test_non_portrait_draft_artwork_is_never_flagged_for_approval(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)
    canon.entities["NUM-ARTWORK-000001"] = make_entity(
        "NUM-ARTWORK-000001",
        "Artwork",
        "knowledge/artwork/NUM-ARTWORK-000001/entity.yaml",
        name="Expression sheet",
        character={"id": "NUM-CHR-000001"},
        category="expression",
        approval_status="draft",
        portrait_slot=False,
    )
    _has_artwork_relationship(canon, "NUM-REL-000001", "NUM-CHR-000001", "NUM-ARTWORK-000001")

    result = ArtworkValidator().validate(context_for(canon))

    assert result.diagnostics == ()
