"""The Canon write guard (Canon Write Access Hardening A1, A9, A7).

One FastAPI dependency protects every route that can write Canon. Each
route declares the capability it needs, for example::

    @router.post("/things", dependencies=[canon_write_guard("canon.write")])

For a request to pass, all of these must hold, in this order:

1. a signed-in session (a passkey sign-in, or the ID-only sign-in while
   local mode allows it) -- otherwise ``401 sign_in_required``;
2. Canon access is set up (A0): ``canon.governing_workspace`` names an
   existing workspace with an active owner -- otherwise
   ``503 canon_access_not_configured``;
3. the user holds the route's capability **in the governing workspace**
   (D13, D15) -- otherwise ``403 permission_denied``. The workspace a
   client sends never decides Canon-write permission.

Passing authorizes the request's Canon write gate (A2) and marks every
person field the write records as ``authenticated`` for a passkey
session, otherwise ``local-unverified`` (A7, B1).

The workspace-membership routes use :data:`MEMBERSHIP_DELEGATED`: steps 1
and 2 run here, and ``numeria_forge.permissions.membership`` checks
``members.manage`` / ``workspace.owner.change`` in the workspace being
changed (it's the target workspace that matters there, not the governing
one).
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status

from numeria_forge.canon_access import inspect_canon_access
from numeria_forge.integrity import current_request_gate
from numeria_forge.auth_store import METHOD_PASSKEY
from numeria_forge.integrity.request_gate import AUTHENTICATED, LOCAL_UNVERIFIED

from app.core.canon_writes import canon_knowledge_root
from app.core.workspace_access import user_can
from app.dependencies import current_session, get_current_user_optional
from app.models.auth import UserSummary

#: Registry value for the member routes; see the module docstring.
MEMBERSHIP_DELEGATED = "members.manage (forge-checked)"

#: "You don't have permission to <...>." (C3)
ACTION_TEXT: dict[str, str] = {
    "canon.write": "change Canon",
    "media.generate": "generate media",
    "media.approve": "approve or review media",
    "media.publish": "publish or release",
    MEMBERSHIP_DELEGATED: "manage workspace members",
}

SIGN_IN_MESSAGE = "Sign in to make changes."

_GUARDS: dict[str, object] = {}


def guard_capability(dependency) -> str | None:
    """The capability a guard dependency enforces (for the route registry tests)."""

    return getattr(dependency, "__canon_capability__", None)


def _resolve(request: Request, capability: str) -> UserSummary:
    user = get_current_user_optional(request)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "sign_in_required", "message": SIGN_IN_MESSAGE},
        )

    report = inspect_canon_access(canon_knowledge_root())
    if not report.ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "canon_access_not_configured",
                "message": "; ".join(report.issues) or "Canon access is not configured.",
            },
        )

    if capability != MEMBERSHIP_DELEGATED and not user_can(
        user.id, capability, report.configured_workspace
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "permission_denied",
                "capability": capability,
                "message": f"You don't have permission to {ACTION_TEXT.get(capability, capability)}.",
            },
        )

    session = current_session(request)
    identity = AUTHENTICATED if session is not None and session.method == METHOD_PASSKEY else LOCAL_UNVERIFIED
    gate = current_request_gate()
    if gate is not None:
        gate.authorize(capability=capability, actor=user.id, identity=identity)
    request.state.canon_actor = user.id
    request.state.canon_actor_identity = identity
    return user


def canon_write_guard(capability: str):
    """``Depends(...)`` for a Canon-writing route needing ``capability``."""

    if capability not in ACTION_TEXT:
        raise ValueError(f"Unknown Canon write capability: {capability!r}")
    dependency = _GUARDS.get(capability)
    if dependency is None:

        def dependency(request: Request) -> UserSummary:
            return _resolve(request, capability)

        dependency.__canon_capability__ = capability
        dependency.__name__ = "canon_write_guard_" + capability.split(" ")[0].replace(".", "_")
        _GUARDS[capability] = dependency
    return Depends(dependency)


def guarded_actor(request: Request) -> str:
    """The guard's session identity, for routes that record a person (A7).

    Request-body actor fields are ignored; this is what gets recorded.
    """

    actor = getattr(request.state, "canon_actor", None)
    if not actor:
        # Only reachable if a route asks for an actor without its guard.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "canon_write_unguarded", "message": "This route has no Canon write guard."},
        )
    return actor
