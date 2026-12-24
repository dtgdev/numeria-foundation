"""Cross-site protection and the local-only boundary (Canon Write Access
Hardening A3 and A8).

Every request passes through :class:`StudioRequestGuard`, a plain ASGI
middleware that runs inside the CORS middleware (so a refusal sent to an
allowed Studio origin still carries CORS headers and the Studio can show
its message). It:

* opens the Canon write **request gate** (A2) for the request, so a Canon
  write the route's guard didn't authorize fails closed;
* refuses any request that didn't arrive on a loopback address, or whose
  ``Host`` isn't a loopback host on the backend's own port (A8, and A3
  rule 5 against DNS rebinding). This applies to reads too: a rebinding
  page could otherwise read the whole Canon;
* for every mutating request (``POST``, ``PUT``, ``PATCH``, ``DELETE``),
  enforces A3 rules 1-4: an exact allowed ``Origin`` (never missing, never
  ``null``), no ``Sec-Fetch-Site: cross-site``, and the
  ``X-Numeria-Request: 1`` header.

Refusals are ``403`` with ``{"detail": {"code": "cross_site_refused",
"message": ...}}`` and the route's handler never runs.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterable
from urllib.parse import urlsplit

from numeria_forge.integrity import request_gate

from app.core import integrity_logger

MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
REQUEST_HEADER = "X-Numeria-Request"
EXTRA_ORIGINS_ENV = "NUMERIA_STUDIO_EXTRA_ORIGINS"
MULTI_USER_ENV = "NUMERIA_MULTI_USER"

DEFAULT_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://localhost:5174",
    "http://localhost:5175",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
    "http://127.0.0.1:5175",
)

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
#: The custom header lists only what the Studio sends (A3 rule 6).
ALLOWED_REQUEST_HEADERS: tuple[str, ...] = (
    "Content-Type",
    REQUEST_HEADER,
)


class StudioConfigurationError(RuntimeError):
    """The backend is configured in a way Goal A doesn't allow; it won't start."""


def _is_loopback_origin(origin: str) -> bool:
    parts = urlsplit(origin)
    return (
        parts.scheme == "http"
        and parts.hostname in {"127.0.0.1", "localhost"}
        and parts.port is not None
        and parts.path in {"", "/"}
        and not parts.query
        and not parts.fragment
        and parts.username is None
    )


def allowed_origins(environ: dict[str, str] | None = None) -> tuple[str, ...]:
    """The exact Studio origins (A3 rule 1).

    Extra origins must themselves be ``http://localhost:<port>`` or
    ``http://127.0.0.1:<port>``; anything else stops the backend starting.
    """

    environ = os.environ if environ is None else environ
    extras = [o.strip().rstrip("/") for o in environ.get(EXTRA_ORIGINS_ENV, "").split(",") if o.strip()]
    bad = [o for o in extras if not _is_loopback_origin(o)]
    if bad:
        raise StudioConfigurationError(
            f"{EXTRA_ORIGINS_ENV} may only list http://localhost:<port> or "
            f"http://127.0.0.1:<port> origins; refusing to start with: {', '.join(bad)}"
        )
    return tuple(dict.fromkeys([*DEFAULT_ORIGINS, *extras]))


def check_bind_address(argv: Iterable[str] | None = None, environ: dict[str, str] | None = None) -> None:
    """A8: refuse to start on anything but loopback, and refuse multi-user mode.

    Reads the host uvicorn was asked to bind (``--host`` / ``UVICORN_HOST``).
    Multi-user mode needs Goal B: B1 passkeys configured for a real host
    (``auth.rp_id`` and https ``auth.origins``), and B2, which doesn't
    exist yet, so it always refuses and says what is missing.
    """

    environ = os.environ if environ is None else environ
    argv = list(sys.argv if argv is None else argv)
    if environ.get(MULTI_USER_ENV, "").strip():
        # B1 (passkeys) is configured in numeria.yaml's `auth:` section; B2
        # (the governing workspace enforced for every user) isn't built
        # yet, so multi-user mode never starts for now.
        from app.core.auth_config import AuthConfigurationError, load_auth_config, multi_user_auth_problems

        try:
            problems = multi_user_auth_problems(load_auth_config(environ=environ))
        except AuthConfigurationError as error:
            problems = [str(error)]
        problems.append("the governing workspace for every user (B2) isn't implemented")
        raise StudioConfigurationError(
            f"{MULTI_USER_ENV} is set, but multi-user mode isn't ready: " + "; ".join(problems) + ". Refusing to start."
        )
    host = environ.get("UVICORN_HOST")
    for index, arg in enumerate(argv):
        if arg == "--host" and index + 1 < len(argv):
            host = argv[index + 1]
        elif arg.startswith("--host="):
            host = arg.split("=", 1)[1]
    if host is not None and host.strip("[]") not in {"127.0.0.1", "::1", "localhost"}:
        raise StudioConfigurationError(
            f"The Studio backend only serves loopback (127.0.0.1 or ::1) in local mode; "
            f"refusing to start on {host!r}."
        )


def _header(scope, name: bytes) -> str | None:
    for key, value in scope.get("headers") or ():
        if key.lower() == name:
            return value.decode("latin-1")
    return None


def _split_host(value: str) -> tuple[str, int | None]:
    value = value.strip().lower()
    if value.startswith("["):
        end = value.find("]")
        host = value[1:end] if end > 0 else value
        rest = value[end + 1 :] if end > 0 else ""
    else:
        host, _, rest = value.partition(":")
        rest = f":{rest}" if rest else ""
    port = None
    if rest.startswith(":"):
        try:
            port = int(rest[1:])
        except ValueError:
            port = -1
    return host, port


class StudioRequestGuard:
    """Plain ASGI middleware; see the module docstring."""

    def __init__(self, app, *, origins: Iterable[str]) -> None:
        self.app = app
        self.origins = frozenset(origins)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        reason = self._refusal(scope)
        if reason is not None:
            integrity_logger.warning(
                "cross_site_refused method=%s path=%s reason=%s", scope.get("method"), scope.get("path"), reason
            )
            await _refuse(send, reason)
            return
        with request_gate():
            await self.app(scope, receive, send)

    def _refusal(self, scope) -> str | None:
        server = scope.get("server") or (None, None)
        server_host, server_port = (server[0], server[1]) if len(server) >= 2 else (None, None)
        if server_host is not None and str(server_host).strip("[]") not in LOOPBACK_HOSTS:
            return "The Studio backend only answers on loopback."

        host_header = _header(scope, b"host")
        if not host_header:
            return "The request has no Host header."
        host, port = _split_host(host_header)
        if host not in LOOPBACK_HOSTS:
            return "The Host header isn't a loopback host."
        if server_port is not None and port != server_port:
            return "The Host header doesn't name this backend's port."

        if scope.get("method", "").upper() not in MUTATING_METHODS:
            return None

        origin = _header(scope, b"origin")
        if origin is None:
            return "Write requests must come from the Studio (no Origin header)."
        if origin.strip().lower() == "null":
            return "Write requests must come from the Studio (Origin: null)."
        if origin.strip().rstrip("/") not in self.origins:
            return "Write requests must come from the Studio (origin not allowed)."
        if (_header(scope, b"sec-fetch-site") or "").strip().lower() == "cross-site":
            return "Write requests must come from the Studio (cross-site request)."
        if (_header(scope, REQUEST_HEADER.lower().encode()) or "").strip() != "1":
            return f"Write requests must send the {REQUEST_HEADER} header."
        return None


async def _refuse(send, message: str) -> None:
    body = json.dumps({"detail": {"code": "cross_site_refused", "message": message}}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 403,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
