"""Studio Draft Lane API (§4.4-4.11, D10, D12).

Every route is under ``/api/workspaces/{workspace_id}/drafts`` and needs a
signed-in active member of that workspace (D10). A draft is addressed only
within the requesting user's own drafts, so another user's draft ID, a
draft that doesn't exist and a workspace the user can't access all give
the same 404 (§4.11). Promotion also needs ``canon.write`` there (D12).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.core.workspace_access import require_workspace_member
from app.services.draft_promotion import draft_promotion, record_base
from app.services.draft_store import DraftError, draft_store
from app.core.canon_guard import canon_write_guard

router = APIRouter(prefix="/api/workspaces/{workspace_id}/drafts", tags=["drafts"])


class RevisionKey(BaseModel):
    device_id: str = Field(min_length=1, max_length=100)
    device_revision: int = Field(ge=1)
    content_sha256: str = Field(min_length=1, max_length=128)


class DraftTarget(BaseModel):
    canon_id: str = Field(min_length=3, max_length=100)
    path: str | None = None
    base_sha256: str = Field(min_length=64, max_length=64)


class SyncRequest(BaseModel):
    kind: str
    title: str = ""
    content: Any
    revision_key: RevisionKey
    base_server_revision: int = Field(ge=0)
    target: DraftTarget | None = None


class PromoteRequest(BaseModel):
    key: str
    draft_revision: int = Field(ge=1)


def _error(error: DraftError) -> JSONResponse:
    return JSONResponse(status_code=error.status, content={"detail": error.detail()})


@router.get("")
def list_drafts(
    discarded: bool = Query(default=False),
    access=Depends(require_workspace_member),
):
    user, workspace_id = access
    try:
        return draft_store.list(user.id, workspace_id, discarded=discarded)
    except DraftError as error:
        return _error(error)


@router.get("/base")
def edit_base(canon_id: str = Query(min_length=3, max_length=100), access=Depends(require_workspace_member)):
    """The record an edit draft starts from, and its hash now (§4.8)."""

    try:
        return record_base(canon_id)
    except DraftError as error:
        return _error(error)


@router.get("/{draft_id}")
def get_draft(draft_id: str, access=Depends(require_workspace_member)):
    user, workspace_id = access
    try:
        return draft_store.get(user.id, workspace_id, draft_id)
    except DraftError as error:
        return _error(error)


@router.put("/{draft_id}")
def sync_draft(draft_id: str, body: SyncRequest, access=Depends(require_workspace_member)):
    user, workspace_id = access
    try:
        return draft_store.sync(
            user.id,
            workspace_id,
            draft_id,
            kind=body.kind,
            title=body.title,
            content=body.content,
            revision_key=body.revision_key.model_dump(),
            base_server_revision=body.base_server_revision,
            target=body.target.model_dump() if body.target else None,
        )
    except DraftError as error:
        return _error(error)


@router.post("/{draft_id}/discard")
def discard_draft(draft_id: str, access=Depends(require_workspace_member)):
    user, workspace_id = access
    try:
        return draft_store.set_discarded(user.id, workspace_id, draft_id, True)
    except DraftError as error:
        return _error(error)


@router.post("/{draft_id}/restore")
def restore_draft(draft_id: str, access=Depends(require_workspace_member)):
    user, workspace_id = access
    try:
        return draft_store.set_discarded(user.id, workspace_id, draft_id, False)
    except DraftError as error:
        return _error(error)


@router.post("/{draft_id}/promote", dependencies=[canon_write_guard("canon.write")])
def promote_draft(draft_id: str, body: PromoteRequest, access=Depends(require_workspace_member)):
    user, workspace_id = access
    try:
        # The Canon write guard (A1) has already required canon.write in the
        # governing workspace (D13); this keeps D10's 404 for drafts the
        # user can't see.
        draft_store.load(user.id, workspace_id, draft_id)
        return draft_promotion.promote(
            user.id, workspace_id, draft_id, key=body.key, draft_revision=body.draft_revision
        )
    except DraftError as error:
        return _error(error)


@router.get("/{draft_id}/promotions/{key}")
def promotion_outcome(draft_id: str, key: str, access=Depends(require_workspace_member)):
    user, workspace_id = access
    try:
        return draft_promotion.outcome(user.id, workspace_id, draft_id, key)
    except DraftError as error:
        return _error(error)
