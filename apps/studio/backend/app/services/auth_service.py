"""Backend for `/api/auth/*` (v0.83.0 -- "Authentication").

Resolves a session the exact same way `numeria_forge.permissions`
already resolves an `actor`: `resolve_user()` against the real Canon,
by id or email, requiring `account_status == "active"`. This service
adds no separate notion of "account": a session is a server-side
record (B1, `app.services.session`, `var/auth/`) pointing at a `User`
entity that already exists in the Canon. `login()` is the ID-only
sign-in (local mode only, while `auth.mode` allows it);
`start_session()` is used by the passkey sign-in once the passkey has
been verified (`app.services.passkey_service`).

Reads go through `compiler_service.get_knowledge_model()`, the same
cached `CanonicalKnowledgeModel` every other v0.8x Studio service
shares -- login/session-resolution are pure reads, no cache
invalidation is ever needed here.
"""

from __future__ import annotations

from numeria_forge.domain.canon.entity import CanonEntity as ForgeCanonEntity
from numeria_forge.permissions import resolve_user

from app.models.auth import UserSummary
from app.services.compiler_service import compiler_service
from numeria_forge.auth_store import METHOD_ID_ONLY, Session

from app.services.session import auth_store


class UnknownUserError(Exception):
    """No active `User` resolves for the given identifier."""


class InactiveUserError(Exception):
    """The identifier resolves to a real `User`, but that `User`'s
    `account_status` isn't `active` -- deliberately distinct from
    `UnknownUserError` so the login screen can say why, not just
    that it failed."""


def _to_summary(user: ForgeCanonEntity) -> UserSummary:
    return UserSummary(
        id=user.id,
        display_name=str(user.get("display_name") or user.id),
        email=str(user.get("email") or ""),
    )


class AuthService:
    def _canon(self):
        return compiler_service.get_knowledge_model().canon

    def list_known_users(self) -> list[UserSummary]:
        """Every active `User` in the Canon -- the sign-in picker's
        entire data source. There's no separate "account" list to
        maintain: if a `User` entity exists and is active, they can
        sign in as themselves."""

        canon = self._canon()
        users = [
            user for user in canon.by_type("User") if user.get("account_status") == "active"
        ]
        users.sort(key=lambda user: str(user.get("display_name") or user.id))

        return [_to_summary(user) for user in users]

    def login(self, identifier: str) -> tuple[UserSummary, str]:
        """Resolves `identifier` (id or email) to an active `User` and
        returns `(summary, signed_session_token)`. Raises
        `UnknownUserError`/`InactiveUserError` rather than returning
        `None` -- the router turns each into a distinct HTTP status
        with a distinct message, matching this project's `code`-
        carrying-exception convention (`PermissionDenied`,
        `MembershipError`)."""

        canon = self._canon()
        user = resolve_user(canon, identifier)

        if user is None:
            raise UnknownUserError(identifier)

        if user.get("account_status") != "active":
            raise InactiveUserError(identifier)

        token, _ = auth_store().create_session(user.id, method=METHOD_ID_ONLY)

        return _to_summary(user), token

    def active_user(self, user_id: str) -> UserSummary | None:
        """The summary of an active `User`, or `None`."""

        user = self._canon().entities.get(user_id)
        if user is None or user.type != "User" or user.get("account_status") != "active":
            return None
        return _to_summary(user)

    def start_session(self, user_id: str, *, method: str, credential_id: str | None = None) -> str:
        """A new server-side session for an already-verified user; returns its token."""

        token, _ = auth_store().create_session(user_id, method=method, credential_id=credential_id)
        return token

    def resolve_session(self, token: str | None) -> tuple[UserSummary, Session] | None:
        """The `User` and live session behind a cookie token, or `None`
        for any reason at all: no cookie, an unknown, revoked or expired
        session, a session started by a passkey that has since been
        removed, or a `User` no longer active. Never raises: this is the
        read every request makes, and an untrusted session must look
        identical to no session."""

        session = auth_store().resolve_session(token)
        if session is None:
            return None
        summary = self.active_user(session.user_id)
        if summary is None:
            return None
        return summary, session


auth_service = AuthService()
