from __future__ import annotations

from pathlib import Path

import pytest

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.scene_plan import (
    ScenePlanResolutionError,
    resolve_scene_plan,
    resolve_story_timeline,
)


def _entity(entity_id: str, entity_type: str, source_path: str, **data) -> CanonEntity:
    return CanonEntity(id=entity_id, type=entity_type, source_path=Path(source_path), data=data)


def _book(book_id: str = "NUM-BOOK-000001") -> CanonEntity:
    return _entity(
        book_id,
        "Book",
        f"knowledge/books/{book_id}/entity.yaml",
        title="The Adventures of Detective Derivative",
        status="CANON",
    )


def _scene(
    scene_id: str = "NUM-SCN-000001",
    *,
    summary: str = "Derivative first encounters Delta.",
    participants: list[str] | None = None,
    location: dict | None = None,
    learning_objectives: list[str] | None = None,
    concepts: list[str] | None = None,
    narrative_beat: str = "origin",
) -> CanonEntity:
    return _entity(
        scene_id,
        "Scene",
        f"knowledge/scenes/{scene_id}/entity.yaml",
        name="Derivative Meets Delta",
        status="CANON",
        summary=summary,
        participants=participants if participants is not None else ["NUM-CHR-000001", "NUM-CHR-000002"],
        location=location if location is not None else {"id": "NUM-LOC-000001"},
        learning_objectives=learning_objectives if learning_objectives is not None else ["NUM-LO-000001"],
        concepts=concepts if concepts is not None else ["NUM-CON-000002"],
        narrative_beat=narrative_beat,
    )


def _scene_plan(
    scene_plan_id: str = "NUM-SCPLAN-000001",
    *,
    status: str = "CANON",
    book_id: str | None = "NUM-BOOK-000001",
    sequence: object = 1,
    purpose: str = "Cold-open the meeting.",
    scene: dict | None = None,
    **extra,
) -> CanonEntity:
    data: dict = {
        "name": "Scene 1: Derivative Meets Delta",
        "status": status,
        "sequence": sequence,
        "purpose": purpose,
    }
    if book_id is not None:
        data["book"] = {"id": book_id}
    if scene is not None:
        data["scene"] = scene
    data.update(extra)
    return _entity(
        scene_plan_id,
        "ScenePlan",
        f"knowledge/scene-plans/{scene_plan_id}/entity.yaml",
        **data,
    )


def _character(character_id: str) -> CanonEntity:
    return _entity(
        character_id, "Character", f"knowledge/characters/{character_id}/entity.yaml",
        name=character_id, status="CANON",
    )


def _location(location_id: str) -> CanonEntity:
    return _entity(
        location_id, "Location", f"knowledge/locations/{location_id}/entity.yaml",
        name=location_id, status="CANON",
    )


# --------------------------------------------------------------- resolve_scene_plan


def test_resolve_scene_plan_own_fields_used_directly(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-CHR-000001"] = _character("NUM-CHR-000001")
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(
        characters=["NUM-CHR-000001"], summary="A ScenePlan-authored summary.",
    )

    resolved = resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)

    assert resolved.scene_plan_id == "NUM-SCPLAN-000001"
    assert resolved.book_id == "NUM-BOOK-000001"
    assert resolved.sequence == 1
    assert resolved.purpose == "Cold-open the meeting."
    assert resolved.characters == ("NUM-CHR-000001",)
    assert resolved.summary == "A ScenePlan-authored summary."
    # No `scene` link -> no Scene-fallback narrative_beat.
    assert resolved.narrative_beat is None


def test_resolve_scene_plan_falls_back_to_linked_scene(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCN-000001"] = _scene()
    canon.entities["NUM-CHR-000001"] = _character("NUM-CHR-000001")
    canon.entities["NUM-CHR-000002"] = _character("NUM-CHR-000002")
    canon.entities["NUM-LOC-000001"] = _location("NUM-LOC-000001")
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(scene={"id": "NUM-SCN-000001"})

    resolved = resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)

    assert resolved.characters == ("NUM-CHR-000001", "NUM-CHR-000002")
    assert resolved.location_id == "NUM-LOC-000001"
    assert resolved.educational_objectives == ("NUM-LO-000001",)
    assert resolved.concepts == ("NUM-CON-000002",)
    assert resolved.narrative_beat == "origin"
    assert resolved.summary == "Derivative first encounters Delta."


def test_resolve_scene_plan_own_characters_override_scene_fallback(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCN-000001"] = _scene()
    canon.entities["NUM-CHR-000003"] = _character("NUM-CHR-000003")
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(
        scene={"id": "NUM-SCN-000001"}, characters=["NUM-CHR-000003"],
    )

    resolved = resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)

    assert resolved.characters == ("NUM-CHR-000003",)


def test_resolve_scene_plan_unknown_id_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-999999", canon=canon)


def test_resolve_scene_plan_wrong_type_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-SCPLAN-000001"] = _entity(
        "NUM-SCPLAN-000001", "Scene", "knowledge/scenes/NUM-SCPLAN-000001/entity.yaml",
        name="Not a ScenePlan", status="CANON",
    )

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)


def test_resolve_scene_plan_non_canon_status_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(status="DRAFT")

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)


def test_resolve_scene_plan_unresolvable_book_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(book_id="NUM-BOOK-999999")

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)


def test_resolve_scene_plan_missing_book_pointer_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(book_id=None)

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)


def test_resolve_scene_plan_non_integer_sequence_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(sequence="one")

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)


def test_resolve_scene_plan_boolean_sequence_raises(tmp_path: Path) -> None:
    # `bool` is a subclass of `int` in Python -- must be rejected explicitly.
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(sequence=True)

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)


def test_resolve_scene_plan_empty_purpose_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(purpose="   ")

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)


def test_resolve_scene_plan_unresolvable_scene_link_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(scene={"id": "NUM-SCN-999999"})

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)


def test_resolve_scene_plan_unresolvable_own_character_pointer_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(characters=["NUM-CHR-999999"])

    with pytest.raises(ScenePlanResolutionError):
        resolve_scene_plan("NUM-SCPLAN-000001", canon=canon)


# ----------------------------------------------------------- resolve_story_timeline


def test_resolve_story_timeline_orders_by_sequence(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(
        "NUM-SCPLAN-000001", sequence=2, purpose="Second.",
    )
    canon.entities["NUM-SCPLAN-000002"] = _scene_plan(
        "NUM-SCPLAN-000002", sequence=1, purpose="First.",
    )

    timeline = resolve_story_timeline("NUM-BOOK-000001", canon=canon)

    assert [plan.scene_plan_id for plan in timeline] == [
        "NUM-SCPLAN-000002",
        "NUM-SCPLAN-000001",
    ]
    assert [plan.sequence for plan in timeline] == [1, 2]


def test_resolve_story_timeline_ignores_draft_scene_plans(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(status="CANON", sequence=1)
    canon.entities["NUM-SCPLAN-000002"] = _scene_plan(
        "NUM-SCPLAN-000002", status="DRAFT", sequence=2,
    )

    timeline = resolve_story_timeline("NUM-BOOK-000001", canon=canon)

    assert len(timeline) == 1
    assert timeline[0].scene_plan_id == "NUM-SCPLAN-000001"


def test_resolve_story_timeline_ignores_other_books(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book("NUM-BOOK-000001")
    canon.entities["NUM-BOOK-000002"] = _book("NUM-BOOK-000002")
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan(book_id="NUM-BOOK-000001", sequence=1)
    canon.entities["NUM-SCPLAN-000002"] = _scene_plan(
        "NUM-SCPLAN-000002", book_id="NUM-BOOK-000002", sequence=1,
    )

    timeline = resolve_story_timeline("NUM-BOOK-000001", canon=canon)

    assert len(timeline) == 1
    assert timeline[0].scene_plan_id == "NUM-SCPLAN-000001"


def test_resolve_story_timeline_duplicate_sequence_raises(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()
    canon.entities["NUM-SCPLAN-000001"] = _scene_plan("NUM-SCPLAN-000001", sequence=1)
    canon.entities["NUM-SCPLAN-000002"] = _scene_plan("NUM-SCPLAN-000002", sequence=1)

    with pytest.raises(ScenePlanResolutionError):
        resolve_story_timeline("NUM-BOOK-000001", canon=canon)


def test_resolve_story_timeline_empty_when_no_scene_plans(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    canon.entities["NUM-BOOK-000001"] = _book()

    timeline = resolve_story_timeline("NUM-BOOK-000001", canon=canon)

    assert timeline == ()
