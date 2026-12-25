"""Server-side Studio sessions (Canon Write Access Hardening B1).

Until B1 the session was a signed, self-contained token: the server kept
no list, so one session couldn't be ended on its own. Now a session is a
random token whose SHA-256 is recorded in ``var/auth/sessions/``
(:class:`numeria_forge.auth_store.AuthStore`). Signing out, removing a
passkey or ``forge auth sessions revoke`` ends it on the server; the
cookie stops working at once, even if replayed.

Lifetimes (plan P4): 12 hours idle, 7 days at most.

The cookie (plan P5) is ``HttpOnly; Secure; SameSite=Strict; Path=/api``.
That works because the Studio and its API are both on ``localhost``
(the same site); ``Secure`` cookies are allowed on ``localhost`` over
plain http. Sessions made by the old signed tokens no longer resolve, so
everyone signs in once more after this change.
"""

from __future__ import annotations

from fastapi import Response

from numeria_forge.auth_store import SESSION_ABSOLUTE_SECONDS, AuthStore

from app.core import repository_root

SESSION_COOKIE_NAME = "numeria_session"
SESSION_COOKIE_PATH = "/api"
SESSION_TTL_SECONDS = SESSION_ABSOLUTE_SECONDS


def auth_store() -> AuthStore:
    """The ``var/auth/`` store of the Canon this backend serves."""

    return AuthStore(repository_root())


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="strict",
        secure=True,
        path=SESSION_COOKIE_PATH,
    )
    # The pre-B1 cookie was set on "/" (SameSite=None); remove it so the
    # browser stops sending a token that no longer means anything.
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="none", secure=True)


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME, path=SESSION_COOKIE_PATH, samesite="strict", secure=True, httponly=True
    )
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="none", secure=True)
