"""Workspace access for drafts and Canon writes (Studio Draft Lane D10-D12).

* **D10:** every draft request names its workspace in the path
  (``/api/workspaces/{workspace_id}/drafts/...``). The server checks that
  the signed-in user is an active member (``workspace.read``); anyone
  else gets **404**, the same as for a draft that doesn't exist, so
  nothing about the workspace or its drafts is revealed.

Canon-write permission (formerly D11 and D12) moved to the single Canon
write guard, ``app.core.canon_guard`` (Canon Write Access Hardening A1):
every Canon-writing route, promotion included, needs its capability in
the configured **governing workspace** (D13). The workspace a client
sends never decides Canon-write permission.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, Path, status

from app.dependencies import require_current_user
from app.models.auth import UserSummary


def _canon():
    from app.services.compiler_service import compiler_service

    return compiler_service.get_knowledge_model().canon


def user_can(user_id: str, action: str, workspace_id: str) -> bool:
    from numeria_forge.permissions import can

    try:
        return can(_canon(), user_id, action, workspace_id=workspace_id)
    except Exception:  # noqa: BLE001 - an unreadable Canon grants nothing
        return False


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "not_found", "message": "Not found."},
    )


def require_workspace_member(
    workspace_id: str = Path(...),
    user: UserSummary = Depends(require_current_user),
) -> tuple[UserSummary, str]:
    """D10: signed in (401 otherwise) and an active member of the workspace (404 otherwise)."""

    if not user_can(user.id, "workspace.read", workspace_id):
        raise _not_found()
    return user, workspace_id
