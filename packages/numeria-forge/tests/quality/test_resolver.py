from __future__ import annotations

from pathlib import Path

import pytest

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.quality.resolver import (
    QUALITY_RESOLVER_VERSION,
    QualityProfileResolutionError,
    ResolvedArtworkQualityProfile,
    default_artwork_quality_profile_id,
    resolve_artwork_quality_profile,
)


def _entity(entity_id: str, entity_type: str, **data: object) -> CanonEntity:
    return CanonEntity(
        id=entity_id,
        type=entity_type,
        source_path=Path(
            f"knowledge/artwork-quality-profiles/{entity_id}/entity.yaml"
        ),
        data=data,
    )


def _valid_quality_profile(**overrides: object) -> CanonEntity:
    data: dict[str, object] = {
        "name": "Numeria Storybook Artwork Quality",
        "status": "CANON",
        "is_default": True,
        "minimum_width": 1536,
        "minimum_height": 1024,
        "allowed_formats": ["png"],
        "require_style_bible": True,
        "require_appearance_bible": True,
        "require_composition_bible": True,
        "require_prompt_checksum": True,
        "require_output_checksum": True,
    }
    data.update(overrides)
    return _entity("NUM-ARTQ-000001", "ArtworkQualityProfile", **data)


def test_resolve_quality_profile_normalizes_every_field(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTQ-000001"] = _valid_quality_profile()

    resolved = resolve_artwork_quality_profile("NUM-ARTQ-000001", canon=canon)

    assert resolved == ResolvedArtworkQualityProfile(
        quality_profile_id="NUM-ARTQ-000001",
        name="Numeria Storybook Artwork Quality",
        minimum_width=1536,
        minimum_height=1024,
        allowed_formats=("png",),
        require_style_bible=True,
        require_appearance_bible=True,
        require_composition_bible=True,
        require_prompt_checksum=True,
        require_output_checksum=True,
        version=QUALITY_RESOLVER_VERSION,
    )


def test_resolve_quality_profile_unknown_id_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    with pytest.raises(QualityProfileResolutionError):
        resolve_artwork_quality_profile("NUM-ARTQ-999999", canon=canon)


def test_resolve_quality_profile_wrong_type_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTQ-000001"] = _entity(
        "NUM-ARTQ-000001", "CompositionBible", name="Not a quality profile"
    )

    with pytest.raises(QualityProfileResolutionError):
        resolve_artwork_quality_profile("NUM-ARTQ-000001", canon=canon)


def test_resolve_quality_profile_non_canon_status_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTQ-000001"] = _valid_quality_profile(status="DRAFT")

    with pytest.raises(QualityProfileResolutionError):
        resolve_artwork_quality_profile("NUM-ARTQ-000001", canon=canon)


@pytest.mark.parametrize(
    "field_name,bad_value",
    [
        ("minimum_width", 0),
        ("minimum_width", -10),
        ("minimum_width", "1536"),
        ("minimum_height", 0),
        ("minimum_height", True),
        ("allowed_formats", []),
        ("allowed_formats", "png"),
        ("require_style_bible", "true"),
        ("require_appearance_bible", None),
        ("require_composition_bible", 1),
        ("require_prompt_checksum", "yes"),
        ("require_output_checksum", "no"),
    ],
)
def test_resolve_quality_profile_invalid_field_raises(
    tmp_path: Path, field_name: str, bad_value: object
) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTQ-000001"] = _valid_quality_profile(**{field_name: bad_value})

    with pytest.raises(QualityProfileResolutionError):
        resolve_artwork_quality_profile("NUM-ARTQ-000001", canon=canon)


def test_resolve_quality_profile_missing_field_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    entity = _valid_quality_profile()
    del entity.data["minimum_width"]
    canon.entities["NUM-ARTQ-000001"] = entity

    with pytest.raises(QualityProfileResolutionError):
        resolve_artwork_quality_profile("NUM-ARTQ-000001", canon=canon)


def test_default_quality_profile_id_returns_the_one_default(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTQ-000001"] = _valid_quality_profile()

    assert default_artwork_quality_profile_id(canon) == "NUM-ARTQ-000001"


def test_default_quality_profile_id_none_when_no_default(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTQ-000001"] = _valid_quality_profile(is_default=False)

    assert default_artwork_quality_profile_id(canon) is None


def test_default_quality_profile_id_none_when_ambiguous(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTQ-000001"] = _valid_quality_profile()
    entity_2 = _valid_quality_profile()
    entity_2 = _entity(
        "NUM-ARTQ-000002", "ArtworkQualityProfile", **entity_2.data
    )
    canon.entities["NUM-ARTQ-000002"] = entity_2

    assert default_artwork_quality_profile_id(canon) is None


def test_default_quality_profile_id_ignores_non_canon_default(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ARTQ-000001"] = _valid_quality_profile(status="DRAFT")

    assert default_artwork_quality_profile_id(canon) is None
