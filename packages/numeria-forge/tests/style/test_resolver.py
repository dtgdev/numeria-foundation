from __future__ import annotations

from pathlib import Path

import pytest

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.style import (
    StyleBibleResolutionError,
    default_style_bible_id,
    resolve_style_bible,
)


def _entity(entity_id: str, entity_type: str, **data) -> CanonEntity:
    return CanonEntity(
        id=entity_id,
        type=entity_type,
        source_path=Path(f"knowledge/style-bibles/{entity_id}/entity.yaml"),
        data=data,
    )


def _valid_style_bible(style_id: str = "NUM-STYLE-000001") -> CanonEntity:
    return _entity(
        style_id,
        "StyleBible",
        name="Numeria Illustration Style",
        status="CANON",
        style_family="Storybook Illustration",
        color_palette={"primary": ["#4F7DFF", "#FFD84D", "#41C784"]},
        line_style="medium",
        lighting="bright",
        rendering="painterly",
        camera="cinematic",
        humor="expressive",
        target_age={"min": 6, "max": 10},
    )


def test_resolve_style_bible_normalizes_every_field(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-STYLE-000001"] = _valid_style_bible()

    resolved = resolve_style_bible("NUM-STYLE-000001", canon=canon)

    assert resolved.style_bible_id == "NUM-STYLE-000001"
    assert resolved.name == "Numeria Illustration Style"
    assert resolved.style_family == "Storybook Illustration"
    assert resolved.color_palette_primary == ("#4F7DFF", "#FFD84D", "#41C784")
    assert resolved.line_style == "medium"
    assert resolved.lighting == "bright"
    assert resolved.rendering == "painterly"
    assert resolved.camera == "cinematic"
    assert resolved.humor == "expressive"
    assert resolved.target_age_min == 6
    assert resolved.target_age_max == 10


def test_resolve_style_bible_unknown_id_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    with pytest.raises(StyleBibleResolutionError):
        resolve_style_bible("NUM-STYLE-999999", canon=canon)


def test_resolve_style_bible_wrong_type_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-STYLE-000001"] = _entity(
        "NUM-STYLE-000001", "Character", name="Not a Style Bible", status="CANON"
    )

    with pytest.raises(StyleBibleResolutionError):
        resolve_style_bible("NUM-STYLE-000001", canon=canon)


def test_resolve_style_bible_non_canon_status_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_style_bible()
    entity.data["status"] = "DRAFT"
    canon.entities["NUM-STYLE-000001"] = entity

    with pytest.raises(StyleBibleResolutionError):
        resolve_style_bible("NUM-STYLE-000001", canon=canon)


def test_resolve_style_bible_missing_governed_field_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_style_bible()
    del entity.data["camera"]
    canon.entities["NUM-STYLE-000001"] = entity

    with pytest.raises(StyleBibleResolutionError, match="camera"):
        resolve_style_bible("NUM-STYLE-000001", canon=canon)


def test_resolve_style_bible_empty_palette_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_style_bible()
    entity.data["color_palette"] = {"primary": []}
    canon.entities["NUM-STYLE-000001"] = entity

    with pytest.raises(StyleBibleResolutionError):
        resolve_style_bible("NUM-STYLE-000001", canon=canon)


def test_default_style_bible_id_unambiguous(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-STYLE-000001"] = _valid_style_bible()

    assert default_style_bible_id(canon) == "NUM-STYLE-000001"


def test_default_style_bible_id_none_when_zero_exist(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    assert default_style_bible_id(canon) is None


def test_default_style_bible_id_none_when_ambiguous(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-STYLE-000001"] = _valid_style_bible("NUM-STYLE-000001")
    canon.entities["NUM-STYLE-000002"] = _valid_style_bible("NUM-STYLE-000002")

    assert default_style_bible_id(canon) is None


def test_default_style_bible_id_ignores_non_canon(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-STYLE-000001"] = _valid_style_bible("NUM-STYLE-000001")
    draft = _valid_style_bible("NUM-STYLE-000002")
    draft.data["status"] = "DRAFT"
    canon.entities["NUM-STYLE-000002"] = draft

    assert default_style_bible_id(canon) == "NUM-STYLE-000001"
