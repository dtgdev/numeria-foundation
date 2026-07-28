from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.artwork_quality_profile import (
    INVALID_ALLOWED_FORMATS_CODE,
    INVALID_DEFAULT_CODE,
    INVALID_MINIMUM_DIMENSION_CODE,
    INVALID_REQUIRE_FLAG_CODE,
    MISSING_NAME_CODE,
    MULTIPLE_DEFAULTS_CODE,
    NOT_FOUND_CODE,
    ArtworkQualityProfileValidator,
)

from .conftest import context_for, make_entity


def _valid_profile(
    canon: Canon,
    profile_id: str = "NUM-ARTQ-000001",
    *,
    is_default: bool = True,
    status: str = "CANON",
) -> None:
    canon.entities[profile_id] = make_entity(
        profile_id,
        "ArtworkQualityProfile",
        f"knowledge/artwork-quality-profiles/{profile_id}/entity.yaml",
        name="Numeria Storybook Artwork Quality",
        status=status,
        is_default=is_default,
        minimum_width=1536,
        minimum_height=1024,
        allowed_formats=["png"],
        require_style_bible=True,
        require_appearance_bible=True,
        require_composition_bible=True,
        require_prompt_checksum=True,
        require_output_checksum=True,
    )


def test_valid_profile_produces_no_diagnostics(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_missing_name_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)
    canon.entities["NUM-ARTQ-000001"].data["name"] = ""

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert MISSING_NAME_CODE in codes
    assert all(d.severity == Severity.WARNING for d in result.diagnostics)


def test_invalid_default_type_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)
    canon.entities["NUM-ARTQ-000001"].data["is_default"] = "yes"

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_DEFAULT_CODE in codes


def test_default_on_non_canon_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon, status="DRAFT")

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_DEFAULT_CODE in codes


def test_multiple_defaults_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon, "NUM-ARTQ-000001")
    _valid_profile(canon, "NUM-ARTQ-000002")

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert MULTIPLE_DEFAULTS_CODE in codes
    assert sum(1 for d in result.diagnostics if d.code == MULTIPLE_DEFAULTS_CODE) == 2


def test_non_positive_minimum_width_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)
    canon.entities["NUM-ARTQ-000001"].data["minimum_width"] = 0

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_MINIMUM_DIMENSION_CODE in codes


def test_non_positive_minimum_height_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)
    canon.entities["NUM-ARTQ-000001"].data["minimum_height"] = -10

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_MINIMUM_DIMENSION_CODE in codes


def test_empty_allowed_formats_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)
    canon.entities["NUM-ARTQ-000001"].data["allowed_formats"] = []

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_ALLOWED_FORMATS_CODE in codes


def test_unrecognized_allowed_format_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)
    canon.entities["NUM-ARTQ-000001"].data["allowed_formats"] = ["png", "tiff"]

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_ALLOWED_FORMATS_CODE in codes


def test_non_boolean_require_flag_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)
    canon.entities["NUM-ARTQ-000001"].data["require_style_bible"] = "yes"

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INVALID_REQUIRE_FLAG_CODE in codes


def test_not_found_warns_on_dangling_take_reference(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)
    canon.entities["NUM-ARTTAKE-000001"] = make_entity(
        "NUM-ARTTAKE-000001",
        "ArtworkTake",
        "knowledge/artwork-takes/NUM-ARTTAKE-000001/entity.yaml",
        artwork={"id": "NUM-ARTWORK-000001"},
        quality={"quality_profile_id": "NUM-ARTQ-999999", "status": "PASS"},
    )

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert NOT_FOUND_CODE in codes


def test_take_referencing_real_profile_produces_no_not_found(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _valid_profile(canon)
    canon.entities["NUM-ARTTAKE-000001"] = make_entity(
        "NUM-ARTTAKE-000001",
        "ArtworkTake",
        "knowledge/artwork-takes/NUM-ARTTAKE-000001/entity.yaml",
        artwork={"id": "NUM-ARTWORK-000001"},
        quality={"quality_profile_id": "NUM-ARTQ-000001", "status": "PASS"},
    )

    result = ArtworkQualityProfileValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert NOT_FOUND_CODE not in codes
