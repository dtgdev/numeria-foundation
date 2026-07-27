"""Backend for `/api/workspaces/{id}/members`, `/transfer-ownership`,
and `/permissions/{user_id}` (v0.82.0 -- "Permissions Studio").

Every mutation here calls straight into `numeria_forge.permissions`
(`add_member`/`change_role`/`remove_member`/`transfer_ownership`) --
the exact same functions `forge workspace member add/role/remove` now
delegates to (see that package's `membership.py` module docstring for
why this was pulled out of the CLI in this release, not just used by
it). This service adds no membership rules of its own: bootstrap,
ownership-transfer gating, and final-owner protection all live in
`numeria_forge`, not duplicated here in Python-behind-FastAPI form.
That was the whole point of centralizing it -- Studio and the CLI can
never quietly drift apart on what "Owner" or "final member" means.

Reads go through `compiler_service.get_knowledge_model()`, the same
cached `CanonicalKnowledgeModel` `workspace_studio_service.py` already
shares. Every write here calls `compiler_service._clear_knowledge_
model_cache()` afterward -- the same invalidation `compiler_service.
compile()` itself performs after a real compile, because a write here
changes the Canon's on-disk shape exactly the way a hand-edited
`entity.yaml` would, and the cached model has no other way to notice.
"""

from __future__ import annotations

from numeria_forge.domain.canon.entity import CanonEntity as ForgeCanonEntity
from numeria_forge.permissions import (
    CAPABILITIES,
    MembershipError,
    add_member as forge_add_member,
    can,
    change_role as forge_change_role,
    remove_member as forge_remove_member,
    resolve_user,
    role_for,
    transfer_ownership as forge_transfer_ownership,
)

from app.core import repository_root
from app.models.workspace_members import (
    MemberDetail,
    PermissionPreview,
    TransferOwnershipResponse,
)
from app.services.compiler_service import compiler_service


class WorkspaceNotFoundError(Exception):
    pass


class MembershipNotFoundError(Exception):
    pass


class MembershipActionError(Exception):
    """Re-raised from `numeria_forge.permissions.MembershipError` (and
    the `PermissionDenied` it wraps) with the exact same stable
    `code` -- the router maps `code`'s prefix to an HTTP status, but
    never needs to inspect message text."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _knowledge_root():
    return repository_root() / "knowledge"


def _display_name(entity: ForgeCanonEntity) -> str:
    return str(entity.get("name") or entity.get("title") or entity.id)


def _capabilities_for(role: str | None) -> list[str]:
    if role is None:
        return []
    return sorted(action for action, roles in CAPABILITIES.items() if role in roles)


def _to_detail(canon, membership: ForgeCanonEntity) -> MemberDetail:
    user = canon.entities.get(membership.get("user"))
    role = str(membership.get("role") or "")
    is_active = membership.get("membership_status") == "active"

    return MemberDetail(
        membership_id=membership.id,
        user_id=str(membership.get("user") or ""),
        display_name=str(user.get("display_name") or user.id) if user else "",
        email=str(user.get("email") or "") if user else "",
        role=role,
        membership_status=str(membership.get("membership_status") or ""),
        capabilities=_capabilities_for(role) if is_active else [],
    )


def _wrap(error: MembershipError) -> MembershipActionError:
    return MembershipActionError(error.code, error.message)


class WorkspaceMembersService:
    def _canon(self):
        return compiler_service.get_knowledge_model().canon

    def _require_workspace(self, workspace_id: str) -> None:
        canon = self._canon()
        if workspace_id not in {e.id for e in canon.by_type("Workspace")}:
            raise WorkspaceNotFoundError(workspace_id)

    def _membership_by_id(self, workspace_id: str, membership_id: str) -> ForgeCanonEntity:
        canon = self._canon()
        membership = canon.entities.get(membership_id)

        if (
            membership is None
            or membership.type != "WorkspaceMembership"
            or membership.get("workspace") != workspace_id
        ):
            raise MembershipNotFoundError(membership_id)

        return membership

    # -- Reads ---------------------------------------------------------

    def list_members(self, workspace_id: str) -> list[MemberDetail]:
        self._require_workspace(workspace_id)
        canon = self._canon()

        memberships = sorted(
            (
                m
                for m in canon.by_type("WorkspaceMembership")
                if m.get("workspace") == workspace_id
            ),
            key=lambda entity: entity.id,
        )

        return [_to_detail(canon, membership) for membership in memberships]

    def get_permission_preview(self, workspace_id: str, user_id: str) -> PermissionPreview:
        self._require_workspace(workspace_id)
        canon = self._canon()

        user = resolve_user(canon, user_id)
        role = role_for(canon, user.id, workspace_id) if user is not None else None

        capabilities: list[str] = []
        denied: list[str] = []

        for action in CAPABILITIES:
            allowed = user is not None and can(canon, user.id, action, workspace_id=workspace_id)
            (capabilities if allowed else denied).append(action)

        return PermissionPreview(
            user_id=user_id,
            role=role,
            capabilities=sorted(capabilities),
            denied=sorted(denied),
        )

    # -- Writes ----------------------------------------------------------

    def add_member(
        self, workspace_id: str, *, user: str, role: str, actor: str | None,
    ) -> MemberDetail:
        self._require_workspace(workspace_id)

        try:
            change = forge_add_member(
                _knowledge_root(), workspace_id=workspace_id, user=user, role=role, actor=actor,
            )
        except MembershipError as error:
            raise _wrap(error) from error
        finally:
            compiler_service._clear_knowledge_model_cache()

        return self._detail_for(workspace_id, change.membership_id)

    def change_member_role(
        self, workspace_id: str, membership_id: str, *, role: str, actor: str,
    ) -> MemberDetail:
        self._require_workspace(workspace_id)
        membership = self._membership_by_id(workspace_id, membership_id)
        user_id = str(membership.get("user") or "")

        try:
            change = forge_change_role(
                _knowledge_root(), workspace_id=workspace_id, user=user_id,
                new_role=role, actor=actor,
            )
        except MembershipError as error:
            raise _wrap(error) from error
        finally:
            compiler_service._clear_knowledge_model_cache()

        return self._detail_for(workspace_id, change.membership_id)

    def remove_member(
        self, workspace_id: str, membership_id: str, *, actor: str,
    ) -> MemberDetail:
        self._require_workspace(workspace_id)
        membership = self._membership_by_id(workspace_id, membership_id)
        user_id = str(membership.get("user") or "")

        try:
            change = forge_remove_member(
                _knowledge_root(), workspace_id=workspace_id, user=user_id, actor=actor,
            )
        except MembershipError as error:
            raise _wrap(error) from error
        finally:
            compiler_service._clear_knowledge_model_cache()

        return self._detail_for(workspace_id, change.membership_id)

    def transfer_ownership(
        self, workspace_id: str, *, to_user: str, actor: str, demote_to: str,
    ) -> TransferOwnershipResponse:
        self._require_workspace(workspace_id)

        try:
            promotion, demotion = forge_transfer_ownership(
                _knowledge_root(), workspace_id=workspace_id, to_user=to_user,
                actor=actor, demote_to=demote_to,
            )
        except MembershipError as error:
            raise _wrap(error) from error
        finally:
            compiler_service._clear_knowledge_model_cache()

        return TransferOwnershipResponse(
            promoted=self._detail_for(workspace_id, promotion.membership_id),
            demoted=(
                self._detail_for(workspace_id, demotion.membership_id)
                if demotion is not None
                else None
            ),
        )

    def _detail_for(self, workspace_id: str, membership_id: str) -> MemberDetail:
        """Re-reads the freshly-written membership through a freshly
        cleared cache -- `forge_add_member`/`forge_change_role`/
        `forge_remove_member` write to disk via their own
        independent `CanonLoader().load(...)`, not through the
        cached model this service normally reads from, so the
        response always reflects the mutation that just happened
        rather than a stale pre-write snapshot."""

        canon = self._canon()
        membership = canon.entities.get(membership_id)

        if membership is None:
            raise MembershipNotFoundError(membership_id)

        return _to_detail(canon, membership)


workspace_members_service = WorkspaceMembersService()
