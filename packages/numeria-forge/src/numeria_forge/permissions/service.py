"""The central authorization evaluator (v0.81.0 -- "Permission
Foundation").

Every `forge` command that mutates a Workspace-scoped resource is
meant to call `require()` here rather than compare
``membership.role == "owner"`` inline -- the brief's own words: "Roles
map to capabilities in one place." This module is that one place.

Deliberately operates on a bare `Canon` (not `KnowledgeQuery`/
`CanonicalKnowledgeModel`) -- most of the CLI's write commands
(`forge project create`, `forge workspace member add`, ...) already
load a `Canon` via `CanonLoader` for their own pre-write checks and
don't otherwise need a full `SemanticGraph`/ontology build, so
requiring one just to ask "is this user allowed to do this" would be
a needless, slower dependency for every caller. `WorkspaceMembership`
is a plain entity type (not a governed ontology relationship), so
nothing here needs graph traversal in the first place -- a linear
scan of `canon.by_type("WorkspaceMembership")` is enough.
"""

from __future__ import annotations

from dataclasses import dataclass

from numeria_forge.domain.canon import Canon, CanonEntity
from numeria_forge.permissions.roles import CAPABILITIES, ROLES

#: v0.81.0's deliberate resolution of a real conflict: `SemanticValidator`
#: (v0.14.0) requires every entity's `status` field to equal `"CANON"`,
#: Canon-wide, with no per-type exception. The active/inactive
#: *account*/*membership* lifecycle this package needs is therefore a
#: separate field on each type (`account_status` on User,
#: `membership_status` on WorkspaceMembership) rather than repurposing
#: `status` -- see docs/architecture/PERMISSIONS.md for the full
#: reasoning.
ACTIVE = "active"


@dataclass(frozen=True, slots=True)
class PermissionDenied(Exception):
    """Raised by `require()`. Carries a stable `code` (never just a
    prose message) so callers -- CLI error output, a future Studio
    error banner, `forge permission check`'s exit code -- can react to
    *why* an action was denied, not just that it was.

    `user_id` is the identifier the caller passed to `require()`
    (may be an email, not yet resolved to a `NUM-USR-######` id --
    see `resolve_user`), preserved as given so the error message stays
    readable even when resolution itself is what failed.
    """

    code: str
    message: str
    user_id: str
    action: str
    workspace_id: str

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.message


_USER_NOT_FOUND = "permissions.denied.user-not-found"
_USER_INACTIVE = "permissions.denied.user-inactive"
_NOT_A_MEMBER = "permissions.denied.not-a-member"
_MEMBERSHIP_INACTIVE = "permissions.denied.membership-inactive"
_UNKNOWN_ACTION = "permissions.denied.unknown-action"
_ROLE_INSUFFICIENT = "permissions.denied.role-insufficient"


def resolve_user(canon: Canon, identifier: str) -> CanonEntity | None:
    """A `User` entity by its own id (``NUM-USR-000001``) or, more
    commonly at the CLI, by email (``dtgdev@gmail.com``) -- every CLI
    surface in this release (`--as-user`, `forge workspace member
    add`'s user argument, `forge permission check --user`) accepts
    either, matching the brief's own examples, which use email
    throughout. Id match is tried first (cheap, exact); email match
    falls back to a full scan since `User` entities aren't indexed by
    email anywhere.
    """

    exact = canon.entities.get(identifier)

    if exact is not None and exact.type == "User":
        return exact

    for user in canon.by_type("User"):
        if user.get("email") == identifier:
            return user

    return None


def active_membership(
    canon: Canon, user_id: str, workspace_id: str
) -> CanonEntity | None:
    """The `WorkspaceMembership` entity connecting `user_id` to
    `workspace_id`, if one exists and is itself `membership_status ==
    "active"`. A revoked membership is deliberately invisible here --
    callers that need to see revoked memberships too (e.g. `forge
    workspace member list`, an audit trail) go through
    `canon.by_type("WorkspaceMembership")` directly instead."""

    for membership in canon.by_type("WorkspaceMembership"):
        if (
            membership.get("user") == user_id
            and membership.get("workspace") == workspace_id
            and membership.get("membership_status") == ACTIVE
        ):
            return membership

    return None


def role_for(canon: Canon, user_id: str, workspace_id: str) -> str | None:
    """The role `user_id` holds on `workspace_id`, or `None` if
    they're not an active member (or the user itself isn't
    `account_status == "active"` -- an inactive User's memberships
    never grant anything, matching `MembershipValidator`'s own
    `canon.permissions.inactive-user-active-membership` check)."""

    user = canon.entities.get(user_id)

    if user is None or user.type != "User" or user.get("account_status") != ACTIVE:
        return None

    membership = active_membership(canon, user_id, workspace_id)

    if membership is None:
        return None

    role = membership.get("role")

    return role if role in ROLES else None


def can(canon: Canon, user_id: str, action: str, *, workspace_id: str) -> bool:
    """`True` if the resolved `User` behind `user_id` (an id or an
    email -- see `resolve_user`) currently holds a role on
    `workspace_id` that `action` allows. `False` for every failure
    mode (unknown user, inactive account, no membership, revoked
    membership, unrecognized action, insufficient role) -- `can()`
    never raises; `require()` below is the raising counterpart for
    callers that want a stable error instead of a boolean."""

    if action not in CAPABILITIES:
        return False

    user = resolve_user(canon, user_id)

    if user is None:
        return False

    role = role_for(canon, user.id, workspace_id)

    if role is None:
        return False

    return role in CAPABILITIES[action]


def require(canon: Canon, user_id: str, action: str, *, workspace_id: str) -> None:
    """`can()`'s raising counterpart -- every `forge` command that
    gates a mutation calls this rather than branching on `can()`
    itself, so every denial in this release carries the same kind of
    stable, inspectable `PermissionDenied` regardless of which
    specific check inside here actually failed (the brief's "Every
    denied action produces a stable diagnostic/code")."""

    if action not in CAPABILITIES:
        raise PermissionDenied(
            code=_UNKNOWN_ACTION,
            message=f"'{action}' is not a recognized capability",
            user_id=user_id,
            action=action,
            workspace_id=workspace_id,
        )

    user = resolve_user(canon, user_id)

    if user is None:
        raise PermissionDenied(
            code=_USER_NOT_FOUND,
            message=f"no User found matching '{user_id}'",
            user_id=user_id,
            action=action,
            workspace_id=workspace_id,
        )

    if user.get("account_status") != ACTIVE:
        raise PermissionDenied(
            code=_USER_INACTIVE,
            message=f"'{user_id}' is not an active User",
            user_id=user_id,
            action=action,
            workspace_id=workspace_id,
        )

    membership = active_membership(canon, user.id, workspace_id)

    if membership is None:
        raise PermissionDenied(
            code=_NOT_A_MEMBER,
            message=f"'{user_id}' is not an active member of '{workspace_id}'",
            user_id=user_id,
            action=action,
            workspace_id=workspace_id,
        )

    role = membership.get("role")

    if role not in CAPABILITIES[action]:
        raise PermissionDenied(
            code=_ROLE_INSUFFICIENT,
            message=(
                f"role '{role}' cannot perform '{action}' "
                f"(allowed: {', '.join(sorted(CAPABILITIES[action]))})"
            ),
            user_id=user_id,
            action=action,
            workspace_id=workspace_id,
        )
