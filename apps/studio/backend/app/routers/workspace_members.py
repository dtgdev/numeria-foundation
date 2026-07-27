"""`/api/workspaces/{id}/members`, `/transfer-ownership`, and
`/permissions/{user_id}` (v0.82.0 -- "Permissions Studio").

    GET    /api/workspaces/{id}/members
    POST   /api/workspaces/{id}/members
    PATCH  /api/workspaces/{id}/members/{membership_id}
    DELETE /api/workspaces/{id}/members/{membership_id}
    POST   /api/workspaces/{id}/transfer-ownership
    GET    /api/workspaces/{id}/permissions/{user_id}

No authentication exists yet (planned v0.83) -- every write endpoint
here takes the acting user explicitly via an `actor` query parameter
(an id or email), the exact same thing the CLI's `--as-user` already
requires. "For commands run without a supplied user during this
transitional release, require an explicit actor... not silent
universal permission" applies just as much to an HTTP request as a
terminal command -- there is no current-session identity to fall back
on here either. `actor` is optional only on `POST .../members`,
matching `add_member()`'s own bootstrap rule (a Workspace's first
membership has no one to authorize against yet).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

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

router = APIRouter(tags=["workspace-members"])

ACTOR_HELP = "The acting user's id or email (no login exists yet -- see PERMISSIONS_STUDIO.md)."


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

        if code.startswith("permissions.denied."):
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
    response_model=MemberDetail,
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    workspace_id: str,
    body: AddMemberRequest,
    actor: str | None = Query(None, description=ACTOR_HELP),
) -> MemberDetail:
    try:
        return workspace_members_service.add_member(
            workspace_id, user=body.user, role=body.role, actor=actor,
        )
    except (WorkspaceNotFoundError, MembershipActionError) as error:
        _raise_for(error)
        raise  # pragma: no cover


@router.patch(
    "/api/workspaces/{workspace_id}/members/{membership_id}",
    response_model=MemberDetail,
)
def change_member_role(
    workspace_id: str,
    membership_id: str,
    body: ChangeRoleRequest,
    actor: str = Query(..., description=ACTOR_HELP),
) -> MemberDetail:
    try:
        return workspace_members_service.change_member_role(
            workspace_id, membership_id, role=body.role, actor=actor,
        )
    except (WorkspaceNotFoundError, MembershipNotFoundError, MembershipActionError) as error:
        _raise_for(error)
        raise  # pragma: no cover


@router.delete(
    "/api/workspaces/{workspace_id}/members/{membership_id}",
    response_model=MemberDetail,
)
def remove_member(
    workspace_id: str,
    membership_id: str,
    actor: str = Query(..., description=ACTOR_HELP),
) -> MemberDetail:
    try:
        return workspace_members_service.remove_member(
            workspace_id, membership_id, actor=actor,
        )
    except (WorkspaceNotFoundError, MembershipNotFoundError, MembershipActionError) as error:
        _raise_for(error)
        raise  # pragma: no cover


@router.post(
    "/api/workspaces/{workspace_id}/transfer-ownership",
    response_model=TransferOwnershipResponse,
)
def transfer_ownership(
    workspace_id: str,
    body: TransferOwnershipRequest,
    actor: str = Query(..., description=ACTOR_HELP),
) -> TransferOwnershipResponse:
    try:
        return workspace_members_service.transfer_ownership(
            workspace_id, to_user=body.to_user, actor=actor, demote_to=body.demote_to,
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
