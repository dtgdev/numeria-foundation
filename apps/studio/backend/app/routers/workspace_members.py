"""`/api/workspaces/{id}/members`, `/transfer-ownership`, and
`/permissions/{user_id}` (v0.82.0 -- "Permissions Studio"; session-
derived actor as of v0.83.0 -- "Authentication").

    GET    /api/workspaces/{id}/members
    POST   /api/workspaces/{id}/members
    PATCH  /api/workspaces/{id}/members/{membership_id}
    DELETE /api/workspaces/{id}/members/{membership_id}
    POST   /api/workspaces/{id}/transfer-ownership
    GET    /api/workspaces/{id}/permissions/{user_id}

v0.82.0's `actor` query parameter is gone -- every write endpoint now
resolves the acting user from the `numeria_session` cookie
(`app.dependencies`), the same way the CLI resolves `--as-user`, just
without a caller having to say who they are on every single call.
`PATCH`/`DELETE .../members/{id}` and `POST .../transfer-ownership`
require a signed-in session (`require_current_user` -- 401 if signed
out). The first owner can only be bootstrapped with the local CLI;
the API never accepts a bootstrap membership. `workspace_members_service.py`'s own
`actor: str | None` parameter shape is unchanged -- only where the
value comes from changed.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_current_user_optional, require_current_user
from app.models.auth import UserSummary
from app.models.workspace_members import (
    AddMemberRequest,
    ChangeRoleRequest,
    MemberDetail,
    PermissionPreview,
    TransferOwnershipRequest,
    TransferOwnershipResponse,
)
from app.services.workspace_members_service import (
    MembershipActionError,
    MembershipNotFoundError,
    WorkspaceNotFoundError,
    workspace_members_service,
)
from app.core.canon_guard import MEMBERSHIP_DELEGATED, canon_write_guard

router = APIRouter(tags=["workspace-members"])


def _raise_for(error: Exception) -> None:
    if isinstance(error, WorkspaceNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No Workspace found with id '{error}'",
        ) from error

    if isinstance(error, MembershipNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No membership found with id '{error}'",
        ) from error

    if isinstance(error, MembershipActionError):
        code = error.code

        if code.startswith("permissions.denied.") or code == "membership.error.bootstrap-cli-only":
            http_status = status.HTTP_403_FORBIDDEN
        elif code in (
            "membership.error.no-workspace",
            "membership.error.no-user",
            "membership.error.not-a-member",
        ):
            http_status = status.HTTP_404_NOT_FOUND
        elif code in (
            "membership.error.final-owner",
            "membership.error.not-an-owner",
            "membership.error.already-member",
        ):
            http_status = status.HTTP_409_CONFLICT
        else:
            # invalid-role, bootstrap-role-required, actor-required
            http_status = status.HTTP_400_BAD_REQUEST

        raise HTTPException(
            status_code=http_status,
            detail={"code": code, "message": error.message},
        ) from error

    raise error


@router.get(
    "/api/workspaces/{workspace_id}/members", response_model=list[MemberDetail]
)
def list_members(workspace_id: str) -> list[MemberDetail]:
    try:
        return workspace_members_service.list_members(workspace_id)
    except (WorkspaceNotFoundError, MembershipActionError) as error:
        _raise_for(error)
        raise  # pragma: no cover - _raise_for always raises


@router.post(
    "/api/workspaces/{workspace_id}/members",
    dependencies=[canon_write_guard(MEMBERSHIP_DELEGATED)],
    response_model=MemberDetail,
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    workspace_id: str,
    body: AddMemberRequest,
    current_user: UserSummary | None = Depends(get_current_user_optional),
) -> MemberDetail:
    try:
        return workspace_members_service.add_member(
            workspace_id,
            user=body.user,
            role=body.role,
            actor=current_user.id if current_user is not None else None,
        )
    except (WorkspaceNotFoundError, MembershipActionError) as error:
        _raise_for(error)
        raise  # pragma: no cover


@router.patch(
    "/api/workspaces/{workspace_id}/members/{membership_id}",
    dependencies=[canon_write_guard(MEMBERSHIP_DELEGATED)],
    response_model=MemberDetail,
)
def change_member_role(
    workspace_id: str,
    membership_id: str,
    body: ChangeRoleRequest,
    current_user: UserSummary = Depends(require_current_user),
) -> MemberDetail:
    try:
        return workspace_members_service.change_member_role(
            workspace_id, membership_id, role=body.role, actor=current_user.id,
        )
    except (WorkspaceNotFoundError, MembershipNotFoundError, MembershipActionError) as error:
        _raise_for(error)
        raise  # pragma: no cover


@router.delete(
    "/api/workspaces/{workspace_id}/members/{membership_id}",
    dependencies=[canon_write_guard(MEMBERSHIP_DELEGATED)],
    response_model=MemberDetail,
)
def remove_member(
    workspace_id: str,
    membership_id: str,
    current_user: UserSummary = Depends(require_current_user),
) -> MemberDetail:
    try:
        return workspace_members_service.remove_member(
            workspace_id, membership_id, actor=current_user.id,
        )
    except (WorkspaceNotFoundError, MembershipNotFoundError, MembershipActionError) as error:
        _raise_for(error)
        raise  # pragma: no cover


@router.post(
    "/api/workspaces/{workspace_id}/transfer-ownership",
    dependencies=[canon_write_guard(MEMBERSHIP_DELEGATED)],
    response_model=TransferOwnershipResponse,
)
def transfer_ownership(
    workspace_id: str,
    body: TransferOwnershipRequest,
    current_user: UserSummary = Depends(require_current_user),
) -> TransferOwnershipResponse:
    try:
        return workspace_members_service.transfer_ownership(
            workspace_id, to_user=body.to_user, actor=current_user.id, demote_to=body.demote_to,
        )
    except (WorkspaceNotFoundError, MembershipActionError) as error:
        _raise_for(error)
        raise  # pragma: no cover


@router.get(
    "/api/workspaces/{workspace_id}/permissions/{user_id}",
    response_model=PermissionPreview,
)
def get_permission_preview(workspace_id: str, user_id: str) -> PermissionPreview:
    try:
        return workspace_members_service.get_permission_preview(workspace_id, user_id)
    except WorkspaceNotFoundError as error:
        _raise_for(error)
        raise  # pragma: no cover
