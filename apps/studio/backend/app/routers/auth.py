"""`/api/auth/*` (v0.83.0 -- "Authentication").

    GET  /api/auth/users   -- known active Users, for the sign-in picker
    POST /api/auth/login   -- resolve an identifier, set the session cookie
    POST /api/auth/logout  -- clear the session cookie
    GET  /api/auth/me      -- the current session's User, or null

No password ever appears anywhere in this router -- `LoginRequest`
carries only `identifier` (an id or email). "Login" here means
confirming the identifier resolves to a real, active `User` in the
Canon, then handing the browser a signed cookie pointing at that
`User`'s id (`app.services.session`). See docs/architecture/
AUTHENTICATION.md for why this is the honest shape for a single-
machine dev tool with no OIDC provider and v0.81.0's own rule against
storing secrets in the Canon.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.dependencies import get_current_user_optional
from app.models.auth import LoginRequest, UserSummary
from app.services.auth_service import InactiveUserError, UnknownUserError, auth_service
from app.services.session import SESSION_COOKIE_NAME, SESSION_TTL_SECONDS

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/users", response_model=list[UserSummary])
def list_users() -> list[UserSummary]:
    return auth_service.list_known_users()


@router.post("/login", response_model=UserSummary)
def login(body: LoginRequest, response: Response) -> UserSummary:
    try:
        summary, token = auth_service.login(body.identifier)
    except UnknownUserError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active User found for '{error}'.",
        ) from error
    except InactiveUserError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User '{error}' is not active.",
        ) from error

    # `samesite="none"` + `secure=True` -- the frontend (localhost:517x)
    # and backend (127.0.0.1:8001) are different hosts, so this is a
    # cross-site request even though both are on the same machine;
    # `Lax` would silently drop the cookie on every fetch. Chromium and
    # Firefox both treat `127.0.0.1`/`localhost` as a secure context, so
    # a `Secure` cookie still round-trips over plain `http://` here --
    # see AUTHENTICATION.md's "Why samesite=none" note.
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="none",
        secure=True,
        path="/",
    )

    return summary


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def logout(response: Response) -> None:
    # `response_model=None` above is load-bearing, not decorative: FastAPI
    # infers a response_model from the `-> None` return annotation, and
    # that inferred `NoneType` model is NOT the same thing as "no response
    # model" for its own internal check -- a 204 route with any inferred
    # model (even `None`-typed) fails `is_body_allowed_for_status_code`'s
    # assertion at import time. Passing `response_model=None` explicitly
    # opts back out.
    response.delete_cookie(
        key=SESSION_COOKIE_NAME, path="/", samesite="none", secure=True
    )


@router.get("/me", response_model=UserSummary | None)
def me(user: UserSummary | None = Depends(get_current_user_optional)) -> UserSummary | None:
    return user


@router.get("/canon-access")
def canon_access(user: UserSummary | None = Depends(get_current_user_optional)) -> dict:
    """What the signed-in session may change (C3), so the Studio can say
    "Sign in to make changes" or "You don't have permission to ..." before
    a write is refused. Read-only. The same rules the Canon write guard
    enforces: capabilities in the configured governing workspace (D13)."""

    from numeria_forge.canon_access import inspect_canon_access

    from app.core.canon_writes import canon_knowledge_root
    from app.core.workspace_access import user_can

    report = inspect_canon_access(canon_knowledge_root())
    capabilities: list[str] = []
    if user is not None and report.ready:
        capabilities = [
            capability
            for capability in ("canon.write", "media.generate", "media.approve", "media.publish", "members.manage")
            if user_can(user.id, capability, report.configured_workspace)
        ]
    return {
        "signed_in": user is not None,
        "ready": report.ready,
        "governing_workspace": report.configured_workspace if report.ready else None,
        "capabilities": capabilities,
        "identity": "local-unverified" if user is not None else None,
    }
