"""The five Release 1 draft kinds and how each one is promoted (Studio Draft Lane §3, D2).

Each kind runs the **same** service code as its direct publish endpoint,
inside the promotion's single ``CanonWrite`` (the services join it via
``open_canon_write``), so a promotion creates exactly the records a
direct publish would, with ledger-allocated IDs.

* ``create`` kinds make new records: ``character`` (Character Creator),
  ``scene`` (Scene creation), ``story-blueprint`` (Story Architect: one
  draft, one transaction for the whole batch).
* ``edit`` kinds change one existing record, named by ``target.canon_id``
  and refused unless it still has ``target.base_sha256`` (§4.8, D5):
  ``learning-block`` (Book Studio text editing) and ``scene-context``
  (Scene Context: one field per draft).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError


class DraftContentInvalid(Exception):
    """The draft's content isn't valid for promotion (422); nothing was written."""

    def __init__(self, message: str, diagnostics: list[str] | None = None) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics or []


@dataclass(frozen=True)
class DraftKind:
    name: str
    mode: str  # "create" | "edit"
    run: Callable[[Any, dict[str, Any] | None], tuple[dict[str, Any], list[str]]]


def _validated(model, content: Any):
    try:
        return model.model_validate(content)
    except ValidationError as error:
        messages = []
        for item in error.errors():
            location = ".".join(str(part) for part in item.get("loc", ()))
            messages.append(f"{location}: {item.get('msg')}" if location else str(item.get("msg")))
        raise DraftContentInvalid("This draft isn't complete yet.", messages) from error


def _character(content: Any, _target) -> tuple[dict[str, Any], list[str]]:
    from app.models.creator import CharacterDraft
    from app.services.creator_service import character_creator_service

    result = character_creator_service.publish(_validated(CharacterDraft, content))
    return result.model_dump(), [result.id]


def _scene(content: Any, _target) -> tuple[dict[str, Any], list[str]]:
    from app.models.creator import SceneDraft
    from app.services.scene_creator_service import scene_creator_service

    result = scene_creator_service.publish(_validated(SceneDraft, content))
    return result.model_dump(), [result.id]


def _story_blueprint(content: Any, _target) -> tuple[dict[str, Any], list[str]]:
    from app.models.story_architect import StoryBlueprintPublishRequest
    from app.services.story_architect_service import story_architect_service

    result = story_architect_service.publish(_validated(StoryBlueprintPublishRequest, content))
    ids = [result.book_id, result.learning_objective_id, *result.scene_ids, *result.relationship_ids]
    return result.model_dump(), ids


def _learning_block(content: Any, target: dict[str, Any] | None) -> tuple[dict[str, Any], list[str]]:
    from app.models.book_studio import LearningBlockUpdate
    from app.services.book_studio_service import update_learning_block

    assert target is not None
    learning = update_learning_block(target["canon_id"], _validated(LearningBlockUpdate, content))
    return {"scene_id": target["canon_id"], "learning": learning}, []


def _scene_context(content: Any, target: dict[str, Any] | None) -> tuple[dict[str, Any], list[str]]:
    from app.models.scene_context import SceneContextApplyRequest
    from app.services.scene_context_service import scene_context_service

    assert target is not None
    request = _validated(SceneContextApplyRequest, content)
    result = scene_context_service.apply(target["canon_id"], request.field, request.value)
    if not result.applied:
        raise DraftContentInvalid("This change can't be applied yet.", list(result.diagnostics))
    return result.model_dump(), []


KINDS: dict[str, DraftKind] = {
    kind.name: kind
    for kind in (
        DraftKind("character", "create", _character),
        DraftKind("scene", "create", _scene),
        DraftKind("story-blueprint", "create", _story_blueprint),
        DraftKind("learning-block", "edit", _learning_block),
        DraftKind("scene-context", "edit", _scene_context),
    )
}
