from __future__ import annotations

from pathlib import Path

import pytest

from numeria_forge.appearance import (
    AppearanceResolutionError,
    find_appearance_for_character,
    resolve_character_appearance,
)
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity


def _entity(entity_id: str, entity_type: str, **data) -> CanonEntity:
    return CanonEntity(
        id=entity_id,
        type=entity_type,
        source_path=Path(f"knowledge/character-appearances/{entity_id}/entity.yaml"),
        data=data,
    )


def _valid_appearance(
    appearance_id: str = "NUM-APPEAR-000001",
    character_id: str = "NUM-CHR-000001",
) -> CanonEntity:
    return _entity(
        appearance_id,
        "CharacterAppearance",
        name="Detective Derivative -- Appearance Bible",
        status="CANON",
        character={"id": character_id},
        hair="Dark Brown",
        eyes="Emerald Green",
        face_shape="Round",
        build="Slim",
        height="child",
        skin_tone="Medium",
        smile="Confident",
        expression_range=["Curious", "Determined", "Joyful"],
        accessories=["Silver Delta Necklace", "Detective Hat", "Detective Coat"],
        forbidden=["No Beard", "No Glasses", "No Mustache"],
    )


def test_resolve_character_appearance_normalizes_every_field(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-APPEAR-000001"] = _valid_appearance()

    resolved = resolve_character_appearance("NUM-APPEAR-000001", canon=canon)

    assert resolved.appearance_id == "NUM-APPEAR-000001"
    assert resolved.character_id == "NUM-CHR-000001"
    assert resolved.hair == "Dark Brown"
    assert resolved.eyes == "Emerald Green"
    assert resolved.face_shape == "Round"
    assert resolved.build == "Slim"
    assert resolved.height == "child"
    assert resolved.skin_tone == "Medium"
    assert resolved.smile == "Confident"
    assert resolved.expression_range == ("Curious", "Determined", "Joyful")
    assert resolved.accessories == ("Silver Delta Necklace", "Detective Hat", "Detective Coat")
    assert resolved.forbidden == ("No Beard", "No Glasses", "No Mustache")


def test_resolve_character_appearance_unknown_id_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    with pytest.raises(AppearanceResolutionError):
        resolve_character_appearance("NUM-APPEAR-999999", canon=canon)


def test_resolve_character_appearance_wrong_type_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-APPEAR-000001"] = _entity(
        "NUM-APPEAR-000001", "Character", name="Not an Appearance Bible", status="CANON"
    )

    with pytest.raises(AppearanceResolutionError):
        resolve_character_appearance("NUM-APPEAR-000001", canon=canon)


def test_resolve_character_appearance_non_canon_status_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_appearance()
    entity.data["status"] = "DRAFT"
    canon.entities["NUM-APPEAR-000001"] = entity

    with pytest.raises(AppearanceResolutionError):
        resolve_character_appearance("NUM-APPEAR-000001", canon=canon)


def test_resolve_character_appearance_missing_field_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_appearance()
    del entity.data["hair"]
    canon.entities["NUM-APPEAR-000001"] = entity

    with pytest.raises(AppearanceResolutionError):
        resolve_character_appearance("NUM-APPEAR-000001", canon=canon)


def test_resolve_character_appearance_no_character_pointer_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_appearance()
    entity.data["character"] = {}
    canon.entities["NUM-APPEAR-000001"] = entity

    with pytest.raises(AppearanceResolutionError):
        resolve_character_appearance("NUM-APPEAR-000001", canon=canon)


def test_resolve_character_appearance_no_expression_range_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_appearance()
    entity.data["expression_range"] = []
    canon.entities["NUM-APPEAR-000001"] = entity

    with pytest.raises(AppearanceResolutionError):
        resolve_character_appearance("NUM-APPEAR-000001", canon=canon)


def test_find_appearance_for_character_single_match(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-APPEAR-000001"] = _valid_appearance()

    assert find_appearance_for_character("NUM-CHR-000001", canon=canon) == "NUM-APPEAR-000001"


def test_find_appearance_for_character_zero_matches_returns_none(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-APPEAR-000001"] = _valid_appearance(character_id="NUM-CHR-000002")

    assert find_appearance_for_character("NUM-CHR-000001", canon=canon) is None


def test_find_appearance_for_character_ambiguous_returns_none(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-APPEAR-000001"] = _valid_appearance("NUM-APPEAR-000001")
    canon.entities["NUM-APPEAR-000002"] = _valid_appearance("NUM-APPEAR-000002")

    assert find_appearance_for_character("NUM-CHR-000001", canon=canon) is None
