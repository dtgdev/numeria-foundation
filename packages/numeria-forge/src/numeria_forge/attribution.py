"""Honest attribution for recorded actors (Canon Write Access Hardening A7).

Every person field a write records (``approved_by``, ``released_by``,
...) gets a sibling ``<field>_identity`` saying how that person was
identified, so nothing treats it as proof of who acted:

* ``authenticated`` -- a Studio session started by a verified passkey
  sign-in (B1). Set by the backend's Canon write guard.
* ``local-unverified`` -- the Studio's ID-only sign-in. Set by the
  backend's Canon write guard on the request gate.
* ``local-os-user`` -- a CLI command run without ``--as-user``; the name
  is the operating-system user.
* ``cli-as-user`` -- a CLI command run with an explicit ``--as-user``.

Only a passkey session is marked ``authenticated``.
"""

from __future__ import annotations

import contextlib
import contextvars
import getpass
import re
from collections.abc import Iterator

from numeria_forge.integrity.request_gate import current_request_gate

LOCAL_OS_USER = "local-os-user"
CLI_AS_USER = "cli-as-user"

_IDENTITY: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "numeria_actor_identity", default=None
)


def local_os_user() -> str:
    """The operating-system user, sanitised for records and ledger labels."""

    try:
        raw = getpass.getuser()
    except Exception:  # noqa: BLE001 - attribution must never block a write
        raw = "unknown"
    return re.sub(r"[^A-Za-z0-9_-]+", "-", raw).strip("-")[:40] or "unknown"


def current_identity() -> str | None:
    """How the acting person was identified, if anything says so."""

    gate = current_request_gate()
    if gate is not None and gate.authorized and gate.identity:
        return gate.identity
    return _IDENTITY.get()


@contextlib.contextmanager
def acting_identity(identity: str) -> Iterator[None]:
    """Mark every person field written inside the block with ``identity``."""

    token = _IDENTITY.set(identity)
    try:
        yield
    finally:
        _IDENTITY.reset(token)


def mark(record: dict, field: str) -> dict:
    """Add ``<field>_identity`` beside ``record[field]`` when it's known."""

    identity = current_identity()
    if identity and record.get(field):
        record[f"{field}_identity"] = identity
    return record


__all__ = [
    "CLI_AS_USER",
    "LOCAL_OS_USER",
    "acting_identity",
    "current_identity",
    "local_os_user",
    "mark",
]
