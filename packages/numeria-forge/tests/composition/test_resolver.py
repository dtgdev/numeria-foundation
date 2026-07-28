from __future__ import annotations

from pathlib import Path

import pytest

from numeria_forge.composition import (
    CompositionResolutionError,
    default_composition_bible_id,
    default_composition_bible_id_for_target_use,
    resolve_composition_bible,
)
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity


def _entity(entity_id: str, entity_type: str, **data) -> CanonEntity:
    return CanonEntity(
        id=entity_id,
        type=entity_type,
        source_path=Path(f"knowledge/composition-bibles/{entity_id}/entity.yaml"),
        data=data,
    )


def _valid_composition(
    composition_id: str = "NUM-COMP-000001",
    *,
    is_default: bool = True,
    status: str = "CANON",
    target_use: list[str] | None = None,
) -> CanonEntity:
    return _entity(
        composition_id,
        "CompositionBible",
        name="Numeria Storybook Composition",
        status=status,
        is_default=is_default,
        camera_distance="medium",
        camera_angle="eye_level",
        subject_placement="rule_of_thirds_left",
        reading_direction="left_to_right",
        focus_strategy="single_primary_subject",
        background_complexity="moderate",
        foreground_density="light",
        negative_space="balanced",
        visual_emphasis="character_action",
        page_orientation="landscape",
        text_safe_area="upper_right",
        horizon_position="middle",
        depth_layers=["foreground", "subject", "background"],
        target_use=target_use if target_use is not None else ["portrait", "scene_illustration"],
    )


def test_resolve_composition_bible_normalizes_every_field(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-COMP-000001"] = _valid_composition()

    resolved = resolve_composition_bible("NUM-COMP-000001", canon=canon)

    assert resolved.composition_bible_id == "NUM-COMP-000001"
    assert resolved.camera_distance == "medium"
    assert resolved.camera_angle == "eye_level"
    assert resolved.subject_placement == "rule_of_thirds_left"
    assert resolved.reading_direction == "left_to_right"
    assert resolved.focus_strategy == "single_primary_subject"
    assert resolved.background_complexity == "moderate"
    assert resolved.foreground_density == "light"
    assert resolved.negative_space == "balanced"
    assert resolved.visual_emphasis == "character_action"
    assert resolved.page_orientation == "landscape"
    assert resolved.text_safe_area == "upper_right"
    assert resolved.horizon_position == "middle"
    assert resolved.depth_layers == ("foreground", "subject", "background")
    assert resolved.target_use == ("portrait", "scene_illustration")


def test_resolve_composition_bible_unknown_id_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    with pytest.raises(CompositionResolutionError):
        resolve_composition_bible("NUM-COMP-999999", canon=canon)


def test_resolve_composition_bible_wrong_type_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-COMP-000001"] = _entity(
        "NUM-COMP-000001", "StyleBible", name="Not a Composition Bible", status="CANON"
    )

    with pytest.raises(CompositionResolutionError):
        resolve_composition_bible("NUM-COMP-000001", canon=canon)


def test_resolve_composition_bible_non_canon_status_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_composition(status="DRAFT")
    canon.entities["NUM-COMP-000001"] = entity

    with pytest.raises(CompositionResolutionError):
        resolve_composition_bible("NUM-COMP-000001", canon=canon)


def test_resolve_composition_bible_missing_scalar_field_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_composition()
    del entity.data["camera_distance"]
    canon.entities["NUM-COMP-000001"] = entity

    with pytest.raises(CompositionResolutionError):
        resolve_composition_bible("NUM-COMP-000001", canon=canon)


def test_resolve_composition_bible_empty_depth_layers_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_composition()
    entity.data["depth_layers"] = []
    canon.entities["NUM-COMP-000001"] = entity

    with pytest.raises(CompositionResolutionError):
        resolve_composition_bible("NUM-COMP-000001", canon=canon)


def test_resolve_composition_bible_empty_target_use_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_composition()
    entity.data["target_use"] = []
    canon.entities["NUM-COMP-000001"] = entity

    with pytest.raises(CompositionResolutionError):
        resolve_composition_bible("NUM-COMP-000001", canon=canon)


def test_default_composition_bible_id_single_default(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-COMP-000001"] = _valid_composition()

    assert default_composition_bible_id(canon) == "NUM-COMP-000001"


def test_default_composition_bible_id_zero_defaults_returns_none(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-COMP-000001"] = _valid_composition(is_default=False)

    assert default_composition_bible_id(canon) is None


def test_default_composition_bible_id_ambiguous_returns_none(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-COMP-000001"] = _valid_composition("NUM-COMP-000001")
    canon.entities["NUM-COMP-000002"] = _valid_composition("NUM-COMP-000002")

    assert default_composition_bible_id(canon) is None


def test_default_composition_bible_id_non_canon_default_ignored(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-COMP-000001"] = _valid_composition(status="DRAFT")

    assert default_composition_bible_id(canon) is None


def test_default_composition_bible_id_for_target_use_matches(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-COMP-000001"] = _valid_composition(
        target_use=["portrait", "scene_illustration"]
    )

    assert (
        default_composition_bible_id_for_target_use(canon, "portrait") == "NUM-COMP-000001"
    )
    assert (
        default_composition_bible_id_for_target_use(canon, "scene_illustration")
        == "NUM-COMP-000001"
    )


def test_default_composition_bible_id_for_target_use_no_match_returns_none(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-COMP-000001"] = _valid_composition(target_use=["portrait"])

    assert default_composition_bible_id_for_target_use(canon, "scene_illustration") is None
