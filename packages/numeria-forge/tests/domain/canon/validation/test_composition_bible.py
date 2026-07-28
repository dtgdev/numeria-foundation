from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.composition_bible import (
    INCOMPATIBLE_TEXT_SAFE_AREA_CODE,
    INVALID_DEPTH_LAYERS_CODE,
    INVALID_TARGET_USE_CODE,
    INVALID_VOCABULARY_CODE_BY_FIELD,
    MISSING_NAME_CODE,
    MULTIPLE_DEFAULTS_CODE,
    NOT_FOUND_CODE,
    UNSUPPORTED_TARGET_CODE,
    CompositionBibleValidator,
)

from .conftest import context_for, make_entity


def _valid_composition(
    canon: Canon,
    composition_id: str = "NUM-COMP-000001",
    *,
    is_default: bool = True,
    status: str = "CANON",
) -> None:
    canon.entities[composition_id] = make_entity(
        composition_id,
        "CompositionBible",
        f"knowledge/composition-bibles/{composition_id}/entity.yaml",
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
        target_use=["portrait", "scene_illustration"],
    )


def test_valid_composition_produces_no_diagnostics(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)

    result = CompositionBibleValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_missing_name_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)
    canon.entities["NUM-COMP-000001"].data["name"] = ""

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert MISSING_NAME_CODE in codes
    assert all(d.severity == Severity.WARNING for d in result.diagnostics)


def test_unrecognized_vocabulary_value_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)
    canon.entities["NUM-COMP-000001"].data["camera_distance"] = "super-zoom"

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_VOCABULARY_CODE_BY_FIELD["camera_distance"] in codes


def test_invalid_default_type_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)
    canon.entities["NUM-COMP-000001"].data["is_default"] = "yes"

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    from numeria_forge.domain.canon.validation.composition_bible import INVALID_DEFAULT_CODE

    assert INVALID_DEFAULT_CODE in codes


def test_default_on_non_canon_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon, status="DRAFT")

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    from numeria_forge.domain.canon.validation.composition_bible import INVALID_DEFAULT_CODE

    assert INVALID_DEFAULT_CODE in codes


def test_multiple_defaults_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon, "NUM-COMP-000001")
    _valid_composition(canon, "NUM-COMP-000002")

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert MULTIPLE_DEFAULTS_CODE in codes
    assert sum(1 for d in result.diagnostics if d.code == MULTIPLE_DEFAULTS_CODE) == 2


def test_invalid_depth_layers_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)
    canon.entities["NUM-COMP-000001"].data["depth_layers"] = ["background", "foreground", "sky"]

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_DEPTH_LAYERS_CODE in codes


def test_empty_target_use_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)
    canon.entities["NUM-COMP-000001"].data["target_use"] = []

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_TARGET_USE_CODE in codes


def test_unsupported_target_use_value_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)
    canon.entities["NUM-COMP-000001"].data["target_use"] = ["portrait", "video"]

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_TARGET_USE_CODE in codes


def test_incompatible_text_safe_area_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)
    canon.entities["NUM-COMP-000001"].data["page_orientation"] = "portrait"
    canon.entities["NUM-COMP-000001"].data["text_safe_area"] = "upper_right"

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INCOMPATIBLE_TEXT_SAFE_AREA_CODE in codes


def test_not_found_warns_on_dangling_take_reference(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)
    canon.entities["NUM-ARTTAKE-000001"] = make_entity(
        "NUM-ARTTAKE-000001",
        "ArtworkTake",
        "knowledge/artwork-takes/NUM-ARTTAKE-000001/entity.yaml",
        artwork={"id": "NUM-ARTWORK-000001"},
        generation={"composition_bible_id": "NUM-COMP-999999"},
    )

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert NOT_FOUND_CODE in codes


def test_unsupported_target_warns_when_take_kind_not_declared(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_composition(canon)
    canon.entities["NUM-COMP-000001"].data["target_use"] = ["portrait"]
    canon.entities["NUM-SCNART-000001"] = make_entity(
        "NUM-SCNART-000001",
        "SceneArtwork",
        "knowledge/scene-artwork/NUM-SCNART-000001/entity.yaml",
        scene={"id": "NUM-SCN-000001"},
    )
    canon.entities["NUM-ARTTAKE-000001"] = make_entity(
        "NUM-ARTTAKE-000001",
        "ArtworkTake",
        "knowledge/artwork-takes/NUM-ARTTAKE-000001/entity.yaml",
        artwork={"id": "NUM-SCNART-000001"},
        generation={"composition_bible_id": "NUM-COMP-000001"},
    )

    result = CompositionBibleValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert UNSUPPORTED_TARGET_CODE in codes
