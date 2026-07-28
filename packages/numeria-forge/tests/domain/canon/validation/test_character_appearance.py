from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.character_appearance import (
    DIAGNOSTIC_CODE,
    DUPLICATE_ENTRY_CODE,
    MISSING_FIELD_CODE,
    CharacterAppearanceValidator,
)

from .conftest import context_for, make_entity


def _valid_appearance(canon: Canon, appearance_id: str = "NUM-APPEAR-000001") -> None:
    canon.entities[appearance_id] = make_entity(
        appearance_id,
        "CharacterAppearance",
        f"knowledge/character-appearances/{appearance_id}/entity.yaml",
        name="Detective Derivative -- Appearance Bible",
        character={"id": "NUM-CHR-000001"},
        hair="Dark Brown",
        eyes="Emerald Green",
        face_shape="Round",
        build="Slim",
        height="child",
        skin_tone="Medium",
        smile="Confident",
        expression_range=["Curious", "Determined", "Joyful"],
        accessories=["Silver Delta Necklace", "Detective Hat"],
        forbidden=["No Beard", "No Glasses"],
    )


def test_valid_appearance_produces_no_diagnostics(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_appearance(canon)

    result = CharacterAppearanceValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_missing_governed_field_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-APPEAR-000001"] = make_entity(
        "NUM-APPEAR-000001",
        "CharacterAppearance",
        "knowledge/character-appearances/NUM-APPEAR-000001/entity.yaml",
        name="Incomplete Appearance",
        character={"id": "NUM-CHR-000001"},
        hair="Dark Brown",
        eyes="Emerald Green",
        face_shape="Round",
        build="Slim",
        height="child",
        skin_tone="Medium",
        # smile deliberately omitted
        expression_range=["Curious"],
    )

    result = CharacterAppearanceValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert MISSING_FIELD_CODE in codes
    assert all(d.severity == Severity.WARNING for d in result.diagnostics)


def test_unrecognized_height_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_appearance(canon)
    canon.entities["NUM-APPEAR-000001"].data["height"] = "giant"

    result = CharacterAppearanceValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert DIAGNOSTIC_CODE in codes
    assert any("giant" in d.message for d in result.diagnostics)


def test_duplicate_accessory_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_appearance(canon)
    canon.entities["NUM-APPEAR-000001"].data["accessories"] = [
        "Detective Hat",
        "detective hat",
    ]

    result = CharacterAppearanceValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert DUPLICATE_ENTRY_CODE in codes


def test_duplicate_forbidden_entry_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_appearance(canon)
    canon.entities["NUM-APPEAR-000001"].data["forbidden"] = ["No Beard", "No Beard"]

    result = CharacterAppearanceValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert DUPLICATE_ENTRY_CODE in codes
