from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.style_bible import (
    DIAGNOSTIC_CODE,
    DUPLICATE_COLOR_CODE,
    INVALID_COLOR_CODE,
    MISSING_FIELD_CODE,
    StyleBibleValidator,
)

from .conftest import context_for, make_entity


def _valid_style_bible(canon: Canon, style_id: str = "NUM-STYLE-000001") -> None:
    canon.entities[style_id] = make_entity(
        style_id,
        "StyleBible",
        f"knowledge/style-bibles/{style_id}/entity.yaml",
        name="Numeria Illustration Style",
        style_family="Storybook Illustration",
        color_palette={"primary": ["#4F7DFF", "#FFD84D", "#41C784"]},
        line_style="medium",
        lighting="bright",
        rendering="painterly",
        camera="cinematic",
    )


def test_valid_style_bible_produces_no_diagnostics(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_style_bible(canon)

    result = StyleBibleValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_missing_governed_field_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-STYLE-000001"] = make_entity(
        "NUM-STYLE-000001",
        "StyleBible",
        "knowledge/style-bibles/NUM-STYLE-000001/entity.yaml",
        name="Incomplete Style",
        style_family="Storybook Illustration",
        color_palette={"primary": ["#4F7DFF"]},
        line_style="medium",
        lighting="bright",
        rendering="painterly",
        # camera deliberately omitted
    )

    result = StyleBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert MISSING_FIELD_CODE in codes
    assert all(d.severity == Severity.WARNING for d in result.diagnostics)


def test_unrecognized_vocabulary_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_style_bible(canon)
    canon.entities["NUM-STYLE-000001"].data["rendering"] = "photorealistic-3d"

    result = StyleBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert DIAGNOSTIC_CODE in codes
    assert any("photorealistic-3d" in d.message for d in result.diagnostics)


def test_invalid_hex_color_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_style_bible(canon)
    canon.entities["NUM-STYLE-000001"].data["color_palette"] = {
        "primary": ["not-a-color", "#41C784"]
    }

    result = StyleBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_COLOR_CODE in codes


def test_duplicate_palette_color_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_style_bible(canon)
    canon.entities["NUM-STYLE-000001"].data["color_palette"] = {
        "primary": ["#4F7DFF", "#4f7dff", "#41C784"]
    }

    result = StyleBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert DUPLICATE_COLOR_CODE in codes
