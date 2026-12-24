"""Passkeys and server-side sessions (Canon Write Access Hardening, B1).

Everything here lives under ``<repository>/var/auth/``: on the machine
running the Studio, git-ignored, and never in Canon (plan decision P1).
A passkey's counter changes on every sign-in, and none of this is story
content, so it doesn't belong in Canon or git history.

Layout::

    var/auth/
      .lock                      one exclusive lock for every change
      credentials/<id>.json      a registered passkey (public key only)
      sessions/<sha256>.json     a session; the token itself is never stored
      challenges/<sha256>.json   single-use sign-in / registration challenges
      enrolment/<sha256>.json    one-time CLI enrolment codes, hashed

Every file is written atomically (temporary file, then rename) with mode
0600, and **every change is durable before the call returns**: the file
is flushed before the rename, and the folder holding it is flushed after
each rename, deletion or new folder (``F_FULLFSYNC`` on macOS, through
:mod:`numeria_forge.integrity.durable`). Otherwise a power cut could
bring back a revoked session or a used challenge or set-up code: the
rename or deletion lives in the folder's entry list, which a file flush
doesn't cover. Losing ``var/auth/`` only means signing in again and
re-enrolling from the CLI; nothing in Canon depends on it.

The WebAuthn ceremonies themselves (verifying signatures) live in the
Studio backend; this module only stores and looks things up, so the CLI
(``forge auth ...``) can use it without a WebAuthn dependency.
"""

from __future__ import annotations

import base64
import contextlib
import fcntl
import hashlib
import json
import os
import secrets
import tempfile
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path

from numeria_forge.integrity.durable import fsync_dir, full_fsync

#: Sessions end after this long without a request (plan P4).
SESSION_IDLE_SECONDS = 12 * 60 * 60
#: ...and after this long in any case (plan P4).
SESSION_ABSOLUTE_SECONDS = 7 * 24 * 60 * 60
#: A sign-in or registration challenge is good for this long, once.
CHALLENGE_SECONDS = 5 * 60
#: A CLI enrolment code is good for this long, once.
ENROLMENT_SECONDS = 15 * 60
#: Adding another passkey from a session needs a passkey sign-in this recent.
RECENT_SIGN_IN_SECONDS = 5 * 60
#: ``last_seen`` is only rewritten when it is at least this stale.
_TOUCH_SECONDS = 60

METHOD_PASSKEY = "passkey"
METHOD_ID_ONLY = "id-only"

_ENROLMENT_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class AuthStoreError(Exception):
    """A request the store refuses (unknown, expired, used or revoked)."""


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sha256(text: str | bytes) -> str:
    data = text.encode("utf-8") if isinstance(text, str) else text
    return hashlib.sha256(data).hexdigest()


@dataclass
class Credential:
    credential_id: str  # base64url
    user_id: str
    public_key: str  # base64url COSE key
    sign_count: int
    label: str
    transports: list[str] = field(default_factory=list)
    created_at: float = 0.0
    last_used_at: float | None = None
    revoked_at: float | None = None
    #: Set when an authenticator reported a counter lower than the stored one.
    counter_warning_at: float | None = None

    @property
    def active(self) -> bool:
        return self.revoked_at is None


@dataclass
class Session:
    session_id: str  # sha256 of the token
    user_id: str
    method: str  # METHOD_PASSKEY or METHOD_ID_ONLY
    created_at: float
    last_seen_at: float
    authenticated_at: float
    credential_id: str | None = None
    revoked_at: float | None = None

    @property
    def active(self) -> bool:
        return self.revoked_at is None

    def expired(self, now: float) -> bool:
        return (
            now - self.created_at > SESSION_ABSOLUTE_SECONDS
            or now - self.last_seen_at > SESSION_IDLE_SECONDS
        )


class AuthStore:
    """The ``var/auth/`` store of one Foundation checkout."""

    def __init__(self, repository_root: Path) -> None:
        self.root = Path(repository_root) / "var" / "auth"

    # ----------------------------------------------------------- plumbing

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        self._make_folder(self.root)
        os.chmod(self.root, 0o700)
        with open(self.root / ".lock", "a+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    @staticmethod
    def _make_folder(folder: Path) -> None:
        """Create ``folder`` (and missing parents), each one durably."""

        missing = []
        current = folder
        while not current.exists():
            missing.append(current)
            current = current.parent
        for path in reversed(missing):
            try:
                path.mkdir()
            except FileExistsError:
                continue
            fsync_dir(path.parent)

    def _folder(self, name: str) -> Path:
        folder = self.root / name
        self._make_folder(folder)
        return folder

    def _write(self, path: Path, data: dict) -> None:
        """Replace ``path`` with ``data`` atomically and durably."""

        self._make_folder(path.parent)
        descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(data, handle, sort_keys=True, indent=2)
                handle.flush()
                full_fsync(handle.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temporary)
            raise
        # The rename is only durable once the folder's entry list is.
        fsync_dir(path.parent)

    @staticmethod
    def _remove(path: Path) -> None:
        """Delete ``path`` durably: a used challenge or set-up code must not
        come back after a power cut."""

        os.unlink(path)
        fsync_dir(path.parent)

    @staticmethod
    def _read(path: Path) -> dict | None:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None

    # -------------------------------------------------------- credentials

    def _credential_path(self, credential_id: str) -> Path:
        # Credential IDs are base64url (no '/'); the hash keeps names short and safe.
        return self.root / "credentials" / f"{_sha256(credential_id)}.json"

    def add_credential(
        self,
        *,
        user_id: str,
        credential_id: bytes,
        public_key: bytes,
        sign_count: int,
        label: str,
        transports: list[str] | None = None,
        now: float | None = None,
    ) -> Credential:
        credential = Credential(
            credential_id=b64url(credential_id),
            user_id=user_id,
            public_key=b64url(public_key),
            sign_count=sign_count,
            label=(label or "Passkey").strip()[:80] or "Passkey",
            transports=list(transports or []),
            created_at=time.time() if now is None else now,
        )
        with self._locked():
            path = self._credential_path(credential.credential_id)
            if path.exists():
                raise AuthStoreError("This passkey is already registered.")
            self._write(path, asdict(credential))
        return credential

    def get_credential(self, credential_id: str) -> Credential | None:
        data = self._read(self._credential_path(credential_id))
        return Credential(**data) if data else None

    def list_credentials(self, user_id: str | None = None, *, include_revoked: bool = False) -> list[Credential]:
        folder = self.root / "credentials"
        if not folder.is_dir():
            return []
        found = []
        for path in sorted(folder.glob("*.json")):
            data = self._read(path)
            if not data:
                continue
            credential = Credential(**data)
            if user_id is not None and credential.user_id != user_id:
                continue
            if not include_revoked and not credential.active:
                continue
            found.append(credential)
        return sorted(found, key=lambda c: c.created_at)

    def record_use(self, credential_id: str, new_count: int, *, now: float | None = None) -> Credential:
        """Store a successful sign-in's counter.

        WebAuthn counters only go up. A lower (non-zero) value suggests a
        cloned authenticator: the sign-in is refused and the credential is
        flagged, so the owner can see it.
        """

        now = time.time() if now is None else now
        with self._locked():
            path = self._credential_path(credential_id)
            data = self._read(path)
            if not data:
                raise AuthStoreError("Unknown passkey.")
            credential = Credential(**data)
            if not credential.active:
                raise AuthStoreError("This passkey has been removed.")
            if (new_count or credential.sign_count) and new_count <= credential.sign_count:
                credential.counter_warning_at = now
                self._write(path, asdict(credential))
                raise AuthStoreError(
                    "This passkey's counter went backwards, which can mean a copied key. "
                    "Sign-in refused; remove the passkey and enrol it again if it is yours."
                )
            credential.sign_count = new_count
            credential.last_used_at = now
            self._write(path, asdict(credential))
            return credential

    def revoke_credential(self, credential_id: str, *, now: float | None = None) -> Credential:
        """Remove a passkey; every session it created ends too."""

        now = time.time() if now is None else now
        with self._locked():
            path = self._credential_path(credential_id)
            data = self._read(path)
            if not data:
                raise AuthStoreError("Unknown passkey.")
            credential = Credential(**data)
            if credential.revoked_at is None:
                credential.revoked_at = now
                self._write(path, asdict(credential))
            for session in self._sessions():
                if session.credential_id == credential_id and session.revoked_at is None:
                    session.revoked_at = now
                    self._write(self._session_path(session.session_id), asdict(session))
            return credential

    # ----------------------------------------------------------- sessions

    def _session_path(self, session_id: str) -> Path:
        if not session_id or any(c not in "0123456789abcdef" for c in session_id):
            raise AuthStoreError("Unknown session.")
        return self.root / "sessions" / f"{session_id}.json"

    def _sessions(self) -> list[Session]:
        folder = self.root / "sessions"
        if not folder.is_dir():
            return []
        sessions = []
        for path in sorted(folder.glob("*.json")):
            data = self._read(path)
            if data:
                sessions.append(Session(**data))
        return sessions

    def create_session(
        self,
        user_id: str,
        *,
        method: str,
        credential_id: str | None = None,
        now: float | None = None,
    ) -> tuple[str, Session]:
        """A new session. Returns the token (for the cookie) and its record.

        Only the token's SHA-256 is stored, so reading ``var/auth/`` doesn't
        give anyone a usable session.
        """

        if method not in (METHOD_PASSKEY, METHOD_ID_ONLY):
            raise ValueError(f"Unknown sign-in method {method!r}")
        now = time.time() if now is None else now
        token = secrets.token_urlsafe(32)
        session = Session(
            session_id=_sha256(token),
            user_id=user_id,
            method=method,
            created_at=now,
            last_seen_at=now,
            authenticated_at=now,
            credential_id=credential_id,
        )
        with self._locked():
            self._write(self._session_path(session.session_id), asdict(session))
        return token, session

    def resolve_session(self, token: str | None, *, now: float | None = None) -> Session | None:
        """The live session for a cookie token, or ``None``.

        Revoked and expired sessions resolve to ``None``. A session made with
        a passkey that has since been removed is also refused.
        """

        if not token:
            return None
        now = time.time() if now is None else now
        session_id = _sha256(token)
        data = self._read(self.root / "sessions" / f"{session_id}.json")
        if not data:
            return None
        session = Session(**data)
        if not session.active or session.expired(now):
            return None
        if session.credential_id is not None:
            credential = self.get_credential(session.credential_id)
            if credential is None or not credential.active:
                return None
        if now - session.last_seen_at >= _TOUCH_SECONDS:
            with self._locked():
                current = self._read(self._session_path(session_id))
                if current and current.get("revoked_at") is None:
                    current["last_seen_at"] = now
                    self._write(self._session_path(session_id), current)
            session.last_seen_at = now
        return session

    def list_sessions(self, user_id: str | None = None, *, now: float | None = None) -> list[Session]:
        """Live sessions (not revoked, not expired), newest first."""

        now = time.time() if now is None else now
        found = [
            s for s in self._sessions()
            if s.active and not s.expired(now) and (user_id is None or s.user_id == user_id)
        ]
        return sorted(found, key=lambda s: s.created_at, reverse=True)

    def revoke_session(self, session_id: str, *, now: float | None = None) -> Session:
        now = time.time() if now is None else now
        with self._locked():
            path = self._session_path(session_id)
            data = self._read(path)
            if not data:
                raise AuthStoreError("Unknown session.")
            session = Session(**data)
            if session.revoked_at is None:
                session.revoked_at = now
                self._write(path, asdict(session))
            return session

    def revoke_sessions(self, *, user_id: str | None = None, now: float | None = None) -> int:
        """End every live session (of one user, or everyone's). Returns how many."""

        now = time.time() if now is None else now
        count = 0
        with self._locked():
            for session in self._sessions():
                if session.revoked_at is None and (user_id is None or session.user_id == user_id):
                    session.revoked_at = now
                    self._write(self._session_path(session.session_id), asdict(session))
                    count += 1
        return count

    # --------------------------------------------------------- challenges

    def create_challenge(
        self, purpose: str, *, user_id: str | None = None, enrolment: str | None = None, now: float | None = None
    ) -> bytes:
        """A fresh random challenge, stored by its hash, usable once."""

        now = time.time() if now is None else now
        challenge = secrets.token_bytes(32)
        record = {"purpose": purpose, "user_id": user_id, "enrolment": enrolment, "created_at": now}
        with self._locked():
            self._write(self._folder("challenges") / f"{_sha256(challenge)}.json", record)
        return challenge

    def consume_challenge(self, challenge: bytes, purpose: str, *, now: float | None = None) -> dict:
        """Take a challenge out of the store. Refuses unknown, reused, expired
        or wrong-purpose challenges; a challenge is deleted on first use."""

        now = time.time() if now is None else now
        with self._locked():
            path = self.root / "challenges" / f"{_sha256(challenge)}.json"
            record = self._read(path)
            if record is None:
                raise AuthStoreError("This sign-in request is unknown or was already used. Try again.")
            self._remove(path)
            if record.get("purpose") != purpose:
                raise AuthStoreError("This request was made for something else. Try again.")
            if now - record["created_at"] > CHALLENGE_SECONDS:
                raise AuthStoreError("This sign-in request expired. Try again.")
            self._prune_challenges(now)
            return record

    def _prune_challenges(self, now: float) -> None:
        folder = self.root / "challenges"
        for path in folder.glob("*.json"):
            record = self._read(path)
            if record and now - record.get("created_at", 0) > CHALLENGE_SECONDS:
                with contextlib.suppress(FileNotFoundError):
                    self._remove(path)

    # --------------------------------------------------------- enrolment

    def create_enrolment(self, user_id: str, *, now: float | None = None) -> str:
        """A one-time code letting ``user_id`` register a passkey (CLI only).

        Only the code's hash is stored. Shown to the operator once.
        """

        now = time.time() if now is None else now
        raw = "".join(secrets.choice(_ENROLMENT_ALPHABET) for _ in range(12))
        code = f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"
        with self._locked():
            self._write(
                self._folder("enrolment") / f"{_sha256(normalise_code(code))}.json",
                {"user_id": user_id, "created_at": now},
            )
        return code

    def peek_enrolment(self, code: str, *, now: float | None = None) -> str:
        """The user a valid, unused code belongs to (without using it up)."""

        now = time.time() if now is None else now
        record = self._read(self.root / "enrolment" / f"{_sha256(normalise_code(code))}.json")
        if record is None or now - record["created_at"] > ENROLMENT_SECONDS:
            raise AuthStoreError("That set-up code is not valid. Ask for a new one with `forge auth enrol`.")
        return record["user_id"]

    def consume_enrolment(self, code: str, *, now: float | None = None) -> str:
        now = time.time() if now is None else now
        with self._locked():
            path = self.root / "enrolment" / f"{_sha256(normalise_code(code))}.json"
            record = self._read(path)
            if record is None:
                raise AuthStoreError("That set-up code is not valid. Ask for a new one with `forge auth enrol`.")
            self._remove(path)
            if now - record["created_at"] > ENROLMENT_SECONDS:
                raise AuthStoreError("That set-up code expired. Ask for a new one with `forge auth enrol`.")
            return record["user_id"]


def normalise_code(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def enrolment_hash(code: str) -> str:
    """How a code is referred to inside a challenge record (never the code itself)."""

    return _sha256(normalise_code(code))
