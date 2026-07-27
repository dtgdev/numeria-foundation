"""Public surface of the v0.81.0 ("Permission Foundation") package --
`can`/`require`, `PermissionDenied`, and the role/capability tables,
re-exported here so callers write `from numeria_forge.permissions
import can, require, PermissionDenied` rather than reaching into
`.service`/`.roles` submodules directly. Mirrors `numeria_forge.
artwork`'s and `numeria_forge.voice`'s own `__init__.py` shape.
"""

from __future__ import annotations

from numeria_forge.permissions.membership import (
    MembershipChange,
    MembershipError,
    add_member,
    change_role,
    remove_member,
    transfer_ownership,
)
from numeria_forge.permissions.roles import CAPABILITIES, ROLES
from numeria_forge.permissions.service import (
    PermissionDenied,
    active_membership,
    can,
    require,
    resolve_user,
    role_for,
)

__all__ = [
    "CAPABILITIES",
    "ROLES",
    "PermissionDenied",
    "MembershipChange",
    "MembershipError",
    "active_membership",
    "add_member",
    "can",
    "change_role",
    "remove_member",
    "require",
    "resolve_user",
    "role_for",
    "transfer_ownership",
]
