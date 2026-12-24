"""The HTTP request gate for Canon writes (Canon Write Access Hardening A2).

The Studio backend opens a :class:`RequestGate` for every HTTP request.
While a gate is open, :class:`~numeria_forge.integrity.writer.CanonWrite`
refuses to start unless the backend's Canon write guard has authorized
that request. A route that reaches a Canon write without the guard -- a
new route, or a call path nobody noticed -- therefore fails with a server
error and writes nothing.

Writes outside a request (the CLI, the production worker, crash
recovery) run with no gate open and are unaffected: they stay
local-trust (requirements §3.2).

The gate object is mutable and shared by reference, so it stays visible
when FastAPI runs a dependency or endpoint in a worker thread (each
thread gets a copy of the context, which still points at the same gate).
"""

from __future__ import annotations

import contextlib
import contextvars
from collections.abc import Iterator
from dataclasses import dataclass, field

#: How the guard identified the person behind an authorized request.
#: An ID-only sign-in is unverified (requirements "Terms").
LOCAL_UNVERIFIED = "local-unverified"
#: A session started by a verified passkey sign-in (B1).
AUTHENTICATED = "authenticated"


@dataclass
class RequestGate:
    """One HTTP request's authorization state for Canon writes."""

    authorized: bool = False
    capability: str | None = None
    actor: str | None = None
    identity: str | None = None
    notes: list[str] = field(default_factory=list)

    def authorize(self, *, capability: str, actor: str, identity: str = LOCAL_UNVERIFIED) -> None:
        self.authorized = True
        self.capability = capability
        self.actor = actor
        self.identity = identity


class CanonWriteUnguarded(RuntimeError):
    """A Canon write was attempted during an HTTP request the Canon write
    guard didn't authorize (A2). Nothing is written."""

    code = "canon_write_unguarded"


_REQUEST_GATE: contextvars.ContextVar[RequestGate | None] = contextvars.ContextVar(
    "numeria_canon_request_gate", default=None
)


def current_request_gate() -> RequestGate | None:
    """The gate for the HTTP request being handled, or ``None`` outside one."""

    return _REQUEST_GATE.get()


@contextlib.contextmanager
def request_gate() -> Iterator[RequestGate]:
    """Open a fresh, unauthorized gate for one HTTP request."""

    gate = RequestGate()
    token = _REQUEST_GATE.set(gate)
    try:
        yield gate
    finally:
        _REQUEST_GATE.reset(token)


def require_authorized_request() -> None:
    """Raise :class:`CanonWriteUnguarded` inside an unauthorized request."""

    gate = _REQUEST_GATE.get()
    if gate is not None and not gate.authorized:
        raise CanonWriteUnguarded(
            "This request reached a Canon write without passing the Canon write guard; "
            "nothing was written."
        )


__all__ = [
    "AUTHENTICATED",
    "LOCAL_UNVERIFIED",
    "CanonWriteUnguarded",
    "RequestGate",
    "current_request_gate",
    "request_gate",
    "require_authorized_request",
]
