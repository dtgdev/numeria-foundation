"""FastAPI dependencies resolving the current session (v0.83.0 --
"Authentication").

Two shapes, matching every other resolved-or-denied pair in this
project (`can()`/`require()`, `PermissionDenied`, `MembershipError`):

- `get_current_user_optional` -- never raises. Used wherever an
  endpoint has a legitimate signed-out case (`GET /api/auth/me`, and
  `POST /api/workspaces/{id}/members`, whose own bootstrap rule means
  the very first membership on a brand-new Workspace has no one to
  authorize against yet -- see `numeria_forge.permissions.membership`).
- `require_current_user` -- raises `401` if signed out. Used by every
  endpoint that actually mutates something on an existing Workspace
  (`PATCH`/`DELETE .../members/{id}`, `POST .../transfer-ownership`).

Both read the same `numeria_session` cookie and delegate the actual
verification to `auth_service.resolve_session()` -- this module is
just the FastAPI-`Depends()` wiring around it, not a second place
session validity gets decided.
"""

from __future__ import annotations

from fastapi import HTTPException, Request, status

from app.models.auth import UserSummary
from app.services.auth_service import auth_service
from app.services.session import SESSION_COOKIE_NAME


def get_current_user_optional(request: Request) -> UserSummary | None:
    """The signed-in `User`, or `None`. Also leaves the live session on
    ``request.state.auth_session`` (B1), so the guard and attribution can
    tell a passkey sign-in from an ID-only one."""

    cached = getattr(request.state, "auth_resolved", None)
    if cached is not None:
        return cached[0]
    resolved = auth_service.resolve_session(request.cookies.get(SESSION_COOKIE_NAME))
    request.state.auth_resolved = resolved if resolved is not None else (None, None)
    request.state.auth_session = resolved[1] if resolved is not None else None
    return resolved[0] if resolved is not None else None


def current_session(request: Request):
    """The live server-side session (``numeria_forge.auth_store.Session``), or `None`."""

    get_current_user_optional(request)
    return getattr(request.state, "auth_session", None)


def require_current_user(request: Request) -> UserSummary:
    user = get_current_user_optional(request)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in required.",
        )

    return user
