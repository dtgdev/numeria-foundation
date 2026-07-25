from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.production_planning import (
    ProductionPlanningValidator,
)

from .conftest import context_for, make_entity


def _scene(canon: Canon) -> None:
    canon.entities["NUM-SCN-000001"] = make_entity(
        "NUM-SCN-000001",
        "Scene",
        "knowledge/scenes/NUM-SCN-000001/entity.yaml",
        name="Derivative Meets Delta",
    )


def _has_shot_relationship(canon: Canon, rel_id: str, target_id: str) -> None:
    canon.entities[rel_id] = make_entity(
        rel_id,
        "HAS_SHOT",
        f"knowledge/relationships/{rel_id}/entity.yaml",
        source={"id": "NUM-SCN-000001", "type": "Scene", "name": "Derivative Meets Delta"},
        target={"id": target_id, "type": "Shot", "name": "A Shot"},
    )


def test_shot_with_has_shot_relationship_produces_no_diagnostics(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _scene(canon)
    canon.entities["NUM-SHOT-000001"] = make_entity(
        "NUM-SHOT-000001",
        "Shot",
        "knowledge/shots/NUM-SHOT-000001/entity.yaml",
        name="Observatory Establishing Shot",
        scene={"id": "NUM-SCN-000001"},
        shot_number=1,
    )
    _has_shot_relationship(canon, "NUM-REL-000001", "NUM-SHOT-000001")

    result = ProductionPlanningValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_shot_with_no_has_shot_relationship_is_a_warning(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _scene(canon)
    canon.entities["NUM-SHOT-000001"] = make_entity(
        "NUM-SHOT-000001",
        "Shot",
        "knowledge/shots/NUM-SHOT-000001/entity.yaml",
        name="Observatory Establishing Shot",
        scene={"id": "NUM-SCN-000001"},
        shot_number=1,
    )
    # No HAS_SHOT relationship entity authored -- the `scene` field is a
    # pointer with no graph edge behind it.

    result = ProductionPlanningValidator().validate(context_for(canon))

    assert result.success is True  # WARNING, not ERROR
    assert len(result.diagnostics) == 1
    diagnostic = result.diagnostics[0]
    assert diagnostic.severity is Severity.WARNING
    assert diagnostic.code == "canon.production-planning.orphaned"
    assert "NUM-SHOT-000001" in diagnostic.message
    assert "HAS_SHOT" in diagnostic.message


def test_page_with_no_has_page_relationship_is_a_warning(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _scene(canon)
    canon.entities["NUM-PAGE-000001"] = make_entity(
        "NUM-PAGE-000001",
        "Page",
        "knowledge/pages/NUM-PAGE-000001/entity.yaml",
        name="The Observatory Garden",
        scene={"id": "NUM-SCN-000001"},
        page_number=1,
    )

    result = ProductionPlanningValidator().validate(context_for(canon))

    assert len(result.diagnostics) == 1
    assert "NUM-PAGE-000001" in result.diagnostics[0].message
    assert "HAS_PAGE" in result.diagnostics[0].message


def test_sequence_with_no_shots_is_a_warning(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _scene(canon)
    canon.entities["NUM-SEQ-000001"] = make_entity(
        "NUM-SEQ-000001",
        "Sequence",
        "knowledge/sequences/NUM-SEQ-000001/entity.yaml",
        name="Opening Approach Sequence",
        scene={"id": "NUM-SCN-000001"},
    )
    # No PART_OF_SEQUENCE relationship targets this Sequence.

    result = ProductionPlanningValidator().validate(context_for(canon))

    assert len(result.diagnostics) == 1
    diagnostic = result.diagnostics[0]
    assert diagnostic.severity is Severity.WARNING
    assert "NUM-SEQ-000001" in diagnostic.message
    assert "groups zero Shots" in diagnostic.message


def test_sequence_with_a_shot_produces_no_diagnostics(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _scene(canon)
    canon.entities["NUM-SEQ-000001"] = make_entity(
        "NUM-SEQ-000001",
        "Sequence",
        "knowledge/sequences/NUM-SEQ-000001/entity.yaml",
        name="Opening Approach Sequence",
        scene={"id": "NUM-SCN-000001"},
    )
    canon.entities["NUM-SHOT-000001"] = make_entity(
        "NUM-SHOT-000001",
        "Shot",
        "knowledge/shots/NUM-SHOT-000001/entity.yaml",
        name="Observatory Establishing Shot",
        scene={"id": "NUM-SCN-000001"},
        shot_number=1,
    )
    _has_shot_relationship(canon, "NUM-REL-000001", "NUM-SHOT-000001")
    canon.entities["NUM-REL-000002"] = make_entity(
        "NUM-REL-000002",
        "PART_OF_SEQUENCE",
        "knowledge/relationships/NUM-REL-000002/entity.yaml",
        source={"id": "NUM-SHOT-000001", "type": "Shot", "name": "A Shot"},
        target={"id": "NUM-SEQ-000001", "type": "Sequence", "name": "A Sequence"},
    )

    result = ProductionPlanningValidator().validate(context_for(canon))

    assert result.diagnostics == ()


def test_asset_with_no_users_is_never_flagged(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-ASSET-000001"] = make_entity(
        "NUM-ASSET-000001",
        "Asset",
        "knowledge/assets/NUM-ASSET-000001/entity.yaml",
        name="Observatory of Change Garden Backdrop",
        asset_type="background",
    )
    # Unused reusable/library Assets are the normal, healthy case.

    result = ProductionPlanningValidator().validate(context_for(canon))

    assert result.diagnostics == ()
