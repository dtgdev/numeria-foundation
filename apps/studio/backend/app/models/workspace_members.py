"""Pydantic request/response models for `/api/workspaces/{id}/members`,
`/transfer-ownership`, and `/permissions/{user_id}` (v0.82.0 --
"Permissions Studio").

`MemberDetail` extends v0.81.0's read-only `MemberRef`
(`app.models.workspace_studio`) with `membership_id` (needed to target
a specific membership for `PATCH`/`DELETE`) and `capabilities` -- the
list of action names this member's role currently grants, resolved
straight from `numeria_forge.permissions.roles.CAPABILITIES` server-
side so the frontend's "Can: / Cannot:" card never needs its own copy
of the role table (see docs/architecture/PERMISSIONS.md: "Roles map
to capabilities in one place" -- this extends that guarantee to the
UI, not just the CLI/backend).
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class MemberDetail(BaseModel):
    membership_id: str
    user_id: str
    display_name: str
    email: str
    role: str
    membership_status: str
    #: Every capability this member's role currently grants (empty for
    #: a revoked membership, or an unrecognized role -- see
    #: `MembershipValidator.canon.permissions.unrecognized-role`).
    capabilities: list[str] = Field(default_factory=list)


class AddMemberRequest(BaseModel):
    #: A `NUM-USR-######` id or an email -- matches every other
    #: `user`-shaped field across this release (`resolve_user`).
    user: str
    role: str


class ChangeRoleRequest(BaseModel):
    role: str


class TransferOwnershipRequest(BaseModel):
    to_user: str
    #: The role the previous sole Owner steps down to. Defaults to
    #: administrator -- "hand off the keys, stay on as an admin," the
    #: common case a raw `member role ... owner` pair doesn't capture
    #: on its own (that would leave two Owners, not a clean handoff).
    demote_to: str = "administrator"


class TransferOwnershipResponse(BaseModel):
    promoted: MemberDetail
    #: `None` when the acting Owner wasn't the *sole* active Owner --
    #: see `numeria_forge.permissions.transfer_ownership`'s own
    #: docstring for why there's no single "the" Owner to demote in
    #: that case.
    demoted: MemberDetail | None = None


class PermissionPreview(BaseModel):
    """What `GET /api/workspaces/{id}/permissions/{user_id}` answers --
    the Studio-side sibling of `forge permission check`, but reporting
    every capability at once rather than checking one action, so the
    "Add Member" dialog can show a live Can/Cannot preview as the
    operator picks a role, before submitting."""

    user_id: str
    #: `None` if `user_id` doesn't resolve to a real User, isn't an
    #: active member of this Workspace, or the User itself isn't
    #: `account_status: active` -- distinct from an empty
    #: `capabilities` list, which would mean "a real, active member
    #: whose role happens to grant nothing" (not possible today, since
    #: every role grants at least `workspace.read`, but kept distinct
    #: for honesty rather than collapsing the two states).
    role: str | None
    capabilities: list[str] = Field(default_factory=list)
    denied: list[str] = Field(default_factory=list)
