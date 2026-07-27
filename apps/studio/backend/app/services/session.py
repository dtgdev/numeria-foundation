"""Signed session tokens (v0.83.0 -- "Authentication").

Deliberately stdlib-only (`hmac`/`hashlib`/`json`/`base64`/`secrets`/
`time`) -- no new pip dependency (`itsdangerous`, `pyjwt`, ...), partly
because this sandbox can't install one to verify it works, but mostly
because the actual need here is small enough that pulling in a
dependency for it would be the wrong trade: a stateless, tamper-evident
token binding a `user_id` to an issue time, checked against a locally
generated secret. That's the whole job.

No server-side session store. This is a single-machine developer tool
(`uvicorn ... --port 8001` on localhost, no public deployment) -- a
signed cookie the browser holds is honest about what security
guarantee actually exists here (a shared machine could still read the
cookie or the secret file; a network attacker cannot, since nothing
leaves the machine). See docs/architecture/AUTHENTICATION.md's "Isn't"
section for what this deliberately does NOT attempt to be.

The secret itself is generated once, on first use, and persisted to a
local file *outside* the Canon (`.session_secret`, sibling to this
backend's `app/` package, gitignored) -- directly following v0.81.0's
own rule, "Do not store passwords, tokens, or authentication secrets
in the Canon," extended here to mean this backend's own signing key
too.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

SESSION_COOKIE_NAME = "numeria_session"

#: 14 days -- long enough that a local developer doesn't re-login
#: every time they restart the backend (the secret persists across
#: restarts too, in the file below), short enough that a stale cookie
#: doesn't linger forever if the machine is later shared.
SESSION_TTL_SECONDS = 60 * 60 * 24 * 14


class InvalidSessionToken(Exception):
    """Raised by `verify_token()` for any reason a token can't be
    trusted: malformed, tampered with, or expired. Deliberately one
    exception type with a `reason` rather than three -- callers (the
    `current_user`/`require_current_user` dependencies) only ever do
    one thing with any of these: treat the session as absent."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _secret_path() -> Path:
    # apps/studio/backend/.session_secret -- this file lives at
    # apps/studio/backend/app/services/session.py, so three parents up
    # is apps/studio/backend/.
    return Path(__file__).resolve().parents[2] / ".session_secret"


def _load_or_create_secret() -> bytes:
    path = _secret_path()

    if path.is_file():
        secret = path.read_bytes()

        if secret:
            return secret

    secret = secrets.token_bytes(32)
    path.write_bytes(secret)

    try:
        path.chmod(0o600)
    except OSError:
        # Best-effort on platforms where chmod semantics differ
        # (e.g. some Windows filesystems) -- the file still isn't
        # committed to git either way (see .gitignore).
        pass

    return secret


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_token(user_id: str, *, issued_at: float | None = None) -> str:
    """A signed `<payload>.<signature>` token binding `user_id` to an
    issue timestamp. `issued_at` is only ever overridden by tests --
    real callers always get the current time."""

    secret = _load_or_create_secret()
    payload = {
        "user_id": user_id,
        "issued_at": issued_at if issued_at is not None else time.time(),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    signature = hmac.new(secret, payload_bytes, hashlib.sha256).digest()

    return f"{_b64encode(payload_bytes)}.{_b64encode(signature)}"


def verify_token(token: str, *, now: float | None = None) -> str:
    """The `user_id` a token was issued for, if it's well-formed,
    correctly signed against this machine's secret, and not older
    than `SESSION_TTL_SECONDS`. Raises `InvalidSessionToken`
    otherwise -- never returns a user id it isn't fully confident in.
    """

    secret = _load_or_create_secret()
    now = now if now is not None else time.time()

    try:
        payload_b64, signature_b64 = token.split(".", 1)
        payload_bytes = _b64decode(payload_b64)
        signature = _b64decode(signature_b64)
    except ValueError as exc:
        raise InvalidSessionToken("malformed") from exc

    expected_signature = hmac.new(secret, payload_bytes, hashlib.sha256).digest()

    # `hmac.compare_digest` -- constant-time comparison, so verifying
    # a forged token doesn't leak timing information about the real
    # signature (matters little for a localhost-only tool, but costs
    # nothing to do correctly).
    if not hmac.compare_digest(signature, expected_signature):
        raise InvalidSessionToken("signature-mismatch")

    try:
        payload = json.loads(payload_bytes)
        user_id = payload["user_id"]
        issued_at = payload["issued_at"]
    except (ValueError, KeyError, TypeError) as exc:
        raise InvalidSessionToken("malformed-payload") from exc

    if not isinstance(user_id, str) or not isinstance(issued_at, (int, float)):
        raise InvalidSessionToken("malformed-payload")

    if now - issued_at > SESSION_TTL_SECONDS:
        raise InvalidSessionToken("expired")

    if now < issued_at:
        # A token claiming to be issued in the future is exactly as
        # untrustworthy as one claiming to be too old -- most likely
        # a forged or corrupted payload, since a real `create_token()`
        # call can never produce this.
        raise InvalidSessionToken("issued-in-future")

    return user_id
