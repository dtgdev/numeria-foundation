"""Backend for `/api/auth/*` (v0.83.0 -- "Authentication").

Resolves a session the exact same way `numeria_forge.permissions`
already resolves an `actor`: `resolve_user()` against the real Canon,
by id or email, requiring `account_status == "active"`. This service
adds no separate notion of "account" -- a session is only ever a
signed pointer (see `app.services.session`) at a `User` entity that
already exists in the Canon. There is deliberately no password, no
credential, nothing to hash or leak: `login()` just confirms the
identifier resolves to a real, active `User` and hands back a token
for that `User`'s id.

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
from app.services.session import InvalidSessionToken, create_token, verify_token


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

        token = create_token(user.id)

        return _to_summary(user), token

    def resolve_session(self, token: str | None) -> UserSummary | None:
        """The `User` a session cookie's token points to, or `None`
        for any reason at all -- no cookie, a malformed/tampered/
        expired token, or a token whose `user_id` no longer resolves
        to a real active `User` (removed or deactivated since the
        token was issued). Never raises: this is the read
        `get_current_user_optional()` calls on every request, and an
        untrusted session should look identical to no session."""

        if not token:
            return None

        try:
            user_id = verify_token(token)
        except InvalidSessionToken:
            return None

        canon = self._canon()
        user = canon.entities.get(user_id)

        if user is None or user.type != "User" or user.get("account_status") != "active":
            return None

        return _to_summary(user)


auth_service = AuthService()
