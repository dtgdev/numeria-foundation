"""Workspace access for drafts and Canon writes (Studio Draft Lane D10-D12).

* **D10:** every draft request names its workspace in the path
  (``/api/workspaces/{workspace_id}/drafts/...``). The server checks that
  the signed-in user is an active member (``workspace.read``); anyone
  else gets **404**, the same as for a draft that doesn't exist, so
  nothing about the workspace or its drafts is revealed.
* **D12:** promotion needs ``canon.write`` in the workspace the draft is
  promoted from.
* **D11 (option a):** the five Release 1 direct publish endpoints need
  sign-in and ``canon.write`` too. They take the workspace from the
  ``X-Numeria-Workspace`` request header.

**Known boundary (owner, 2026-12-17 20:02):** every other Canon-writing
endpoint is outside D11 and stays unauthenticated. They must be secured
before the Studio is opened to more than one user or to any network
beyond the owner's machine.
"""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException, Path, status

from app.dependencies import require_current_user
from app.models.auth import UserSummary

WORKSPACE_HEADER = "X-Numeria-Workspace"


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


def require_canon_write_in(user: UserSummary, workspace_id: str) -> None:
    """D12: ``canon.write`` in the workspace (403 otherwise)."""

    if not user_can(user.id, "canon.write", workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "canon_write_forbidden",
                "message": "You don't have permission to write Canon in this workspace.",
            },
        )


def require_direct_canon_write(
    workspace_id: str | None = Header(default=None, alias=WORKSPACE_HEADER),
    user: UserSummary = Depends(require_current_user),
) -> UserSummary:
    """D11 (a): the Release 1 direct publish endpoints need sign-in and ``canon.write``."""

    if not workspace_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "workspace_required",
                "message": f"Send the active workspace in the {WORKSPACE_HEADER} header.",
            },
        )
    require_canon_write_in(user, workspace_id)
    return user
