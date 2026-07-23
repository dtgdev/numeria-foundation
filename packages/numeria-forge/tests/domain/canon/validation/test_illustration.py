from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.illustration import IllustrationValidator

from .conftest import context_for, make_entity


def test_character_with_artwork_prompt_produces_no_diagnostics(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/NUM-CHR-000001/entity.yaml",
        name="Derivative",
        artwork_prompt="A detective made of shifting light.",
    )

    result = IllustrationValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_character_with_no_artwork_prompt_is_a_warning(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/NUM-CHR-000001/entity.yaml",
        name="Derivative",
    )

    result = IllustrationValidator().validate(context_for(canon))

    assert result.success is True  # WARNING, not ERROR -- does not fail validation
    assert len(result.diagnostics) == 1
    diagnostic = result.diagnostics[0]
    assert diagnostic.severity is Severity.WARNING
    assert diagnostic.code == "canon.illustration.missing"
    assert "NUM-CHR-000001" in diagnostic.message


def test_character_with_blank_artwork_prompt_is_still_a_warning(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/NUM-CHR-000001/entity.yaml",
        name="Derivative",
        artwork_prompt="   ",
    )

    result = IllustrationValidator().validate(context_for(canon))

    assert len(result.diagnostics) == 1


def test_non_character_entities_are_never_checked(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CON-000001"] = make_entity(
        "NUM-CON-000001",
        "Concept",
        "knowledge/concepts/NUM-CON-000001/entity.yaml",
        name="Derivative",
    )

    result = IllustrationValidator().validate(context_for(canon))

    assert result.diagnostics == ()
