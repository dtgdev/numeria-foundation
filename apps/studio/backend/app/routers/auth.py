"""`/api/auth/*`: sign-in, sessions and passkeys.

    GET    /api/auth/config                     how sign-in works here (public)
    GET    /api/auth/users                      the ID-only sign-in picker (id-only mode only)
    POST   /api/auth/login                      ID-only sign-in (id-only mode only)
    POST   /api/auth/logout                     end this session (server-side)
    GET    /api/auth/me                         the signed-in User, or null
    GET    /api/auth/canon-access               what this session may change (C3)
    POST   /api/auth/passkey/options            a sign-in challenge (B1)
    POST   /api/auth/passkey/verify             sign in with a passkey (B1)
    POST   /api/auth/passkey/register/options   a registration challenge (B1)
    POST   /api/auth/passkey/register/verify    register a passkey (B1)
    GET    /api/auth/sessions                   your live sessions
    DELETE /api/auth/sessions/{session_id}      end one of them
    GET    /api/auth/passkeys                   your passkeys
    DELETE /api/auth/passkeys/{credential_id}   remove one (its sessions end)

Sessions are server-side (`var/auth/`, `app.services.session`). In
multi-user mode, and in local mode with `auth.mode: passkey`, the
ID-only sign-in and the user list answer 404 (B1, plan P2).
"""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel

from numeria_forge.auth_store import METHOD_PASSKEY, AuthStoreError

from app.core.auth_config import load_auth_config
from app.dependencies import current_session, get_current_user_optional, require_current_user
from app.models.auth import LoginRequest, UserSummary
from app.services import passkey_service
from app.services.auth_service import InactiveUserError, UnknownUserError, auth_service
from app.services.session import auth_store, clear_session_cookie, set_session_cookie

ID_ONLY_OFF = {
    "code": "id_only_sign_in_disabled",
    "message": "Sign in with a passkey. ID-only sign-in is turned off here.",
}


def _require_id_only_allowed() -> None:
    if not load_auth_config().id_only_allowed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ID_ONLY_OFF)


def _passkey_error(error: passkey_service.PasskeyError) -> HTTPException:
    return HTTPException(status_code=error.status, detail={"code": error.code, "message": error.message})


class RegisterOptionsRequest(BaseModel):
    enrolment_code: str | None = None


class RegisterRequest(BaseModel):
    credential: dict
    label: str = "Passkey"
    enrolment_code: str | None = None

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/config")
def config() -> dict:
    """How sign-in works on this Studio (public, read-only)."""

    auth = load_auth_config()
    return {
        "mode": auth.mode,
        "id_only_sign_in": auth.id_only_allowed,
        "passkeys": bool(auth.rp_id and auth.origins),
        "rp_id": auth.rp_id,
    }


@router.get("/users", response_model=list[UserSummary])
def list_users() -> list[UserSummary]:
    _require_id_only_allowed()
    return auth_service.list_known_users()


@router.post("/login", response_model=UserSummary)
def login(body: LoginRequest, response: Response) -> UserSummary:
    _require_id_only_allowed()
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

    set_session_cookie(response, token)
    return summary


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def logout(request: Request, response: Response) -> None:
    # `response_model=None` is load-bearing: FastAPI would otherwise infer
    # a `NoneType` model from `-> None`, which a 204 route can't have.
    session = current_session(request)
    if session is not None:
        auth_store().revoke_session(session.session_id)
    clear_session_cookie(response)


@router.get("/me", response_model=UserSummary | None)
def me(user: UserSummary | None = Depends(get_current_user_optional)) -> UserSummary | None:
    return user


@router.get("/canon-access")
def canon_access(request: Request, user: UserSummary | None = Depends(get_current_user_optional)) -> dict:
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
        "identity": _identity(current_session(request)) if user is not None else None,
        "signed_in_with": current_session(request).method if user is not None else None,
    }


def _identity(session) -> str:
    from numeria_forge.integrity.request_gate import AUTHENTICATED, LOCAL_UNVERIFIED

    return AUTHENTICATED if session is not None and session.method == METHOD_PASSKEY else LOCAL_UNVERIFIED


# ---------------------------------------------------------------- passkeys (B1)


@router.post("/passkey/options")
def passkey_options() -> dict:
    try:
        return passkey_service.sign_in_options()
    except passkey_service.PasskeyError as error:
        raise _passkey_error(error) from error


@router.post("/passkey/verify", response_model=UserSummary)
def passkey_verify(response: Response, credential: dict = Body(...)) -> UserSummary:
    try:
        result = passkey_service.sign_in(credential)
    except passkey_service.PasskeyError as error:
        raise _passkey_error(error) from error
    set_session_cookie(response, result.token)
    return result.user


@router.post("/passkey/register/options")
def passkey_register_options(request: Request, body: RegisterOptionsRequest) -> dict:
    try:
        return passkey_service.registration_options(body.enrolment_code, current_session(request))
    except passkey_service.PasskeyError as error:
        raise _passkey_error(error) from error


@router.post("/passkey/register/verify", response_model=UserSummary)
def passkey_register(request: Request, body: RegisterRequest) -> UserSummary:
    try:
        return passkey_service.register(body.credential, body.label, body.enrolment_code, current_session(request))
    except passkey_service.PasskeyError as error:
        raise _passkey_error(error) from error


# ------------------------------------------------------- your sessions and passkeys


@router.get("/sessions")
def list_sessions(request: Request, user: UserSummary = Depends(require_current_user)) -> list[dict]:
    this = current_session(request)
    return [
        {
            "session_id": s.session_id,
            "signed_in_with": s.method,
            "created_at": s.created_at,
            "last_seen_at": s.last_seen_at,
            "current": this is not None and s.session_id == this.session_id,
        }
        for s in auth_store().list_sessions(user.id)
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def end_session(session_id: str, user: UserSummary = Depends(require_current_user)) -> None:
    mine = {s.session_id for s in auth_store().list_sessions(user.id)}
    if session_id not in mine:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "No such session of yours."})
    auth_store().revoke_session(session_id)


@router.get("/passkeys")
def list_passkeys(user: UserSummary = Depends(require_current_user)) -> list[dict]:
    return [
        {
            "credential_id": c.credential_id,
            "label": c.label,
            "created_at": c.created_at,
            "last_used_at": c.last_used_at,
            "counter_warning": c.counter_warning_at is not None,
        }
        for c in auth_store().list_credentials(user.id)
    ]


@router.delete("/passkeys/{credential_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def remove_passkey(credential_id: str, user: UserSummary = Depends(require_current_user)) -> None:
    store = auth_store()
    credential = store.get_credential(credential_id)
    if credential is None or credential.user_id != user.id or not credential.active:
        raise HTTPException(status_code=404, detail={"code": "passkey_not_found", "message": "No such passkey of yours."})
    try:
        store.revoke_credential(credential_id)
    except AuthStoreError as error:
        raise HTTPException(status_code=404, detail={"code": "passkey_not_found", "message": str(error)}) from error
