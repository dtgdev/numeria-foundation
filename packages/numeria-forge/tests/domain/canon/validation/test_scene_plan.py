from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.scene_plan import (
    DUPLICATE_SEQUENCE_CODE,
    INVALID_TRANSITION_CODE,
    MISSING_NAME_CODE,
    MISSING_PARTICIPANTS_CODE,
    MISSING_PURPOSE_CODE,
    MISSING_REQUIRED_OUTPUTS_CODE,
    ORPHANED_SCENE_LINK_CODE,
    UNKNOWN_REQUIRED_OUTPUT_CODE,
    ScenePlanValidator,
)

from .conftest import context_for, make_entity


def _scene_plan(
    canon: Canon,
    scene_plan_id: str = "NUM-SCPLAN-000001",
    *,
    name: str = "Scene 1: Derivative Meets Delta",
    status: str = "CANON",
    book_id: str = "NUM-BOOK-000001",
    sequence: object = 1,
    purpose: str = "Cold-open the meeting.",
    scene: dict | None = None,
    characters: list[str] | None = None,
    required_outputs: list[str] | None = None,
    transition: str | None = None,
) -> None:
    data: dict = {
        "name": name,
        "status": status,
        "book": {"id": book_id},
        "sequence": sequence,
        "purpose": purpose,
    }
    if scene is not None:
        data["scene"] = scene
    if characters is not None:
        data["characters"] = characters
    if required_outputs is not None:
        data["required_outputs"] = required_outputs
    if transition is not None:
        data["transition"] = transition
    canon.entities[scene_plan_id] = make_entity(
        scene_plan_id,
        "ScenePlan",
        f"knowledge/scene-plans/{scene_plan_id}/entity.yaml",
        **data,
    )


def _scene(canon: Canon, scene_id: str = "NUM-SCN-000001", *, participants: list[str] | None = None) -> None:
    canon.entities[scene_id] = make_entity(
        scene_id,
        "Scene",
        f"knowledge/scenes/{scene_id}/entity.yaml",
        name="Derivative Meets Delta",
        status="CANON",
        participants=participants if participants is not None else ["NUM-CHR-000001"],
    )


def _codes(diagnostics) -> set[str]:
    return {d.code for d in diagnostics}


def test_clean_scene_plan_has_no_diagnostics(empty_canon: Canon) -> None:
    _scene_plan(
        empty_canon,
        characters=["NUM-CHR-000001"],
        required_outputs=["artwork", "voice"],
        transition="cut",
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert result.diagnostics == ()


def test_missing_name_flagged(empty_canon: Canon) -> None:
    _scene_plan(empty_canon, name="", characters=["NUM-CHR-000001"], required_outputs=["artwork"])

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert MISSING_NAME_CODE in _codes(result.diagnostics)
    assert all(d.severity == Severity.WARNING for d in result.diagnostics if d.code == MISSING_NAME_CODE)


def test_missing_purpose_flagged(empty_canon: Canon) -> None:
    _scene_plan(empty_canon, purpose="   ", characters=["NUM-CHR-000001"], required_outputs=["artwork"])

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert MISSING_PURPOSE_CODE in _codes(result.diagnostics)


def test_invalid_transition_flagged(empty_canon: Canon) -> None:
    _scene_plan(
        empty_canon,
        characters=["NUM-CHR-000001"],
        required_outputs=["artwork"],
        transition="wipe",
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert INVALID_TRANSITION_CODE in _codes(result.diagnostics)


def test_valid_transition_not_flagged(empty_canon: Canon) -> None:
    _scene_plan(
        empty_canon,
        characters=["NUM-CHR-000001"],
        required_outputs=["artwork"],
        transition="dissolve",
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert INVALID_TRANSITION_CODE not in _codes(result.diagnostics)


def test_missing_required_outputs_flagged(empty_canon: Canon) -> None:
    _scene_plan(empty_canon, characters=["NUM-CHR-000001"], required_outputs=[])

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert MISSING_REQUIRED_OUTPUTS_CODE in _codes(result.diagnostics)


def test_unknown_required_output_flagged(empty_canon: Canon) -> None:
    _scene_plan(
        empty_canon, characters=["NUM-CHR-000001"], required_outputs=["artwork", "storyboard"],
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert UNKNOWN_REQUIRED_OUTPUT_CODE in _codes(result.diagnostics)


def test_orphaned_scene_link_flagged(empty_canon: Canon) -> None:
    _scene_plan(
        empty_canon,
        characters=["NUM-CHR-000001"],
        required_outputs=["artwork"],
        scene={"id": "NUM-SCN-999999"},
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert ORPHANED_SCENE_LINK_CODE in _codes(result.diagnostics)


def test_valid_scene_link_not_flagged(empty_canon: Canon) -> None:
    _scene(empty_canon)
    _scene_plan(
        empty_canon,
        required_outputs=["artwork"],
        scene={"id": "NUM-SCN-000001"},
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert ORPHANED_SCENE_LINK_CODE not in _codes(result.diagnostics)
    # Scene-fallback should supply participants -- no missing-participants warning either.
    assert MISSING_PARTICIPANTS_CODE not in _codes(result.diagnostics)


def test_missing_participants_flagged_when_no_own_characters_and_no_scene(empty_canon: Canon) -> None:
    _scene_plan(empty_canon, required_outputs=["artwork"])

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert MISSING_PARTICIPANTS_CODE in _codes(result.diagnostics)


def test_missing_participants_flagged_when_scene_has_none(empty_canon: Canon) -> None:
    _scene(empty_canon, participants=[])
    _scene_plan(
        empty_canon,
        required_outputs=["artwork"],
        scene={"id": "NUM-SCN-000001"},
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert MISSING_PARTICIPANTS_CODE in _codes(result.diagnostics)


def test_own_characters_satisfy_participants_without_scene_link(empty_canon: Canon) -> None:
    _scene_plan(
        empty_canon, characters=["NUM-CHR-000001"], required_outputs=["artwork"],
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert MISSING_PARTICIPANTS_CODE not in _codes(result.diagnostics)


def test_duplicate_sequence_flagged_per_book(empty_canon: Canon) -> None:
    _scene_plan(
        empty_canon, "NUM-SCPLAN-000001", characters=["NUM-CHR-000001"],
        required_outputs=["artwork"], sequence=1,
    )
    _scene_plan(
        empty_canon, "NUM-SCPLAN-000002", characters=["NUM-CHR-000001"],
        required_outputs=["artwork"], sequence=1,
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert DUPLICATE_SEQUENCE_CODE in _codes(result.diagnostics)
    duplicate_diagnostics = [d for d in result.diagnostics if d.code == DUPLICATE_SEQUENCE_CODE]
    assert len(duplicate_diagnostics) == 2  # one per offending ScenePlan


def test_duplicate_sequence_not_flagged_across_different_books(empty_canon: Canon) -> None:
    _scene_plan(
        empty_canon, "NUM-SCPLAN-000001", book_id="NUM-BOOK-000001",
        characters=["NUM-CHR-000001"], required_outputs=["artwork"], sequence=1,
    )
    _scene_plan(
        empty_canon, "NUM-SCPLAN-000002", book_id="NUM-BOOK-000002",
        characters=["NUM-CHR-000001"], required_outputs=["artwork"], sequence=1,
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert DUPLICATE_SEQUENCE_CODE not in _codes(result.diagnostics)


def test_draft_scene_plans_not_scanned_for_duplicate_sequence(empty_canon: Canon) -> None:
    _scene_plan(
        empty_canon, "NUM-SCPLAN-000001", status="DRAFT",
        characters=["NUM-CHR-000001"], required_outputs=["artwork"], sequence=1,
    )
    _scene_plan(
        empty_canon, "NUM-SCPLAN-000002", status="DRAFT",
        characters=["NUM-CHR-000001"], required_outputs=["artwork"], sequence=1,
    )

    result = ScenePlanValidator().validate(context_for(empty_canon))

    assert DUPLICATE_SEQUENCE_CODE not in _codes(result.diagnostics)
