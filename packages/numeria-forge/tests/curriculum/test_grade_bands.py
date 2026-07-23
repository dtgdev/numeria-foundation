from __future__ import annotations

from pathlib import Path

import pytest

from numeria_forge.curriculum.grade_bands import (
    GradeBandCatalogError,
    load_grade_bands,
)


def test_loads_bands_in_file_order(tmp_path: Path) -> None:
    curriculum_dir = tmp_path / "curriculum"
    curriculum_dir.mkdir()
    (curriculum_dir / "grade-bands.yaml").write_text(
        """
grade_bands:
  Early:
    ages: "5-7"
  Explorer:
    ages: "7-9"
""".strip(),
        encoding="utf-8",
    )

    catalog = load_grade_bands(tmp_path)

    assert catalog.names() == ("Early", "Explorer")
    assert catalog.get("Early").ages == "5-7"
    assert catalog.contains("Explorer")
    assert not catalog.contains("Nonexistent")
    assert catalog.get("Nonexistent") is None


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(GradeBandCatalogError):
        load_grade_bands(tmp_path)


def test_invalid_yaml_raises(tmp_path: Path) -> None:
    curriculum_dir = tmp_path / "curriculum"
    curriculum_dir.mkdir()
    (curriculum_dir / "grade-bands.yaml").write_text(
        "grade_bands: [not, a, mapping]", encoding="utf-8"
    )

    with pytest.raises(GradeBandCatalogError):
        load_grade_bands(tmp_path)


def test_missing_top_level_key_raises(tmp_path: Path) -> None:
    curriculum_dir = tmp_path / "curriculum"
    curriculum_dir.mkdir()
    (curriculum_dir / "grade-bands.yaml").write_text(
        "something_else: true", encoding="utf-8"
    )

    with pytest.raises(GradeBandCatalogError):
        load_grade_bands(tmp_path)
