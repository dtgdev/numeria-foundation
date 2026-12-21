"""Tests can never spend money (Canon Write Access Hardening C4).

Used by the forge and Studio backend ``conftest.py`` files:

* :func:`refuse_real_provider_keys` -- a test run with a real provider key
  in its environment fails at start-up. With no key, every paid provider
  (OpenAI artwork, OpenAI voice, Anthropic drafting and assistance)
  refuses before any network call, so the only providers that can run
  are the placeholder doubles.
* :class:`NetworkGuard` -- blocks every outbound connection and DNS lookup
  that isn't loopback (or a Unix socket), and records each attempt.
  The per-test fixture asserts that no external host was contacted.
* :func:`ready_provider_ids` -- the providers that can actually run in
  this process; the suites assert it's only the placeholder doubles.
"""

from __future__ import annotations

import ipaddress
import os
import re
import socket
from dataclasses import dataclass, field

#: Environment variables that would let a paid provider run.
PROVIDER_KEY_PATTERN = re.compile(r"(_API_KEY|_API_TOKEN|_SECRET_KEY)$")
KNOWN_PROVIDER_KEYS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY")

#: Providers that never contact anything outside this process.
PROVIDER_DOUBLES = frozenset({"placeholder-artwork", "placeholder-voice"})


class RealProviderKeyPresent(RuntimeError):
    """A test run started with a real provider key in its environment."""


class ExternalNetworkBlocked(ConnectionRefusedError):
    """A test tried to reach a host that isn't loopback."""


def provider_keys_present(environ=None) -> list[str]:
    """Provider keys that could be real. The AI test double's sentinel key
    (``ai_double.TEST_DOUBLE_KEY``) isn't one: it only works with the double."""

    from numeria_forge.testing.ai_double import TEST_DOUBLE_KEY

    environ = os.environ if environ is None else environ
    return sorted(
        name
        for name, value in environ.items()
        if value.strip()
        and value.strip() != TEST_DOUBLE_KEY
        and (name in KNOWN_PROVIDER_KEYS or PROVIDER_KEY_PATTERN.search(name))
    )


def refuse_real_provider_keys(environ=None) -> None:
    present = provider_keys_present(environ)
    if present:
        raise RealProviderKeyPresent(
            "Refusing to run tests with provider keys in the environment "
            f"({', '.join(present)}): tests must never be able to spend money (C4). "
            "Unset them for the test run."
        )


def _is_local_address(address) -> bool:
    if isinstance(address, (str, bytes)):
        # AF_UNIX path, or a bare host string.
        host = address.decode() if isinstance(address, bytes) else address
        if "/" in host or host.startswith("\0"):
            return True
        return _is_local_host(host)
    if isinstance(address, tuple) and address:
        return _is_local_host(str(address[0]))
    return False


def _is_local_host(host: str) -> bool:
    host = host.strip("[]").lower()
    if host in {"localhost", "", "testserver"}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host.endswith(".localhost")


@dataclass
class NetworkGuard:
    """Blocks non-loopback connections and DNS lookups; see the module docstring."""

    attempts: list[str] = field(default_factory=list)
    _originals: dict = field(default_factory=dict)

    def install(self) -> "NetworkGuard":
        if self._originals:
            return self
        guard = self
        original_connect = socket.socket.connect
        original_connect_ex = socket.socket.connect_ex
        original_getaddrinfo = socket.getaddrinfo

        def connect(sock, address):
            guard._check(sock, address)
            return original_connect(sock, address)

        def connect_ex(sock, address):
            guard._check(sock, address)
            return original_connect_ex(sock, address)

        def getaddrinfo(host, *args, **kwargs):
            if host is not None and not _is_local_host(str(host)):
                guard._block(f"DNS lookup of {host}")
            return original_getaddrinfo(host, *args, **kwargs)

        self._originals = {
            "connect": original_connect,
            "connect_ex": original_connect_ex,
            "getaddrinfo": original_getaddrinfo,
        }
        socket.socket.connect = connect
        socket.socket.connect_ex = connect_ex
        socket.getaddrinfo = getaddrinfo
        return self

    def uninstall(self) -> None:
        if not self._originals:
            return
        socket.socket.connect = self._originals["connect"]
        socket.socket.connect_ex = self._originals["connect_ex"]
        socket.getaddrinfo = self._originals["getaddrinfo"]
        self._originals = {}

    def _check(self, sock, address) -> None:
        family = getattr(sock, "family", None)
        if family == getattr(socket, "AF_UNIX", object()):
            return
        if not _is_local_address(address):
            self._block(f"connection to {address!r}")

    def _block(self, what: str) -> None:
        self.attempts.append(what)
        raise ExternalNetworkBlocked(f"Tests may not contact external hosts (C4): {what}")

    def take(self) -> list[str]:
        attempts, self.attempts = self.attempts, []
        return attempts


def ready_provider_ids() -> set[str]:
    """Generation providers that could actually run in this process."""

    from numeria_forge.generation.defaults import build_default_registry

    ready = set()
    for provider in build_default_registry().list_providers():
        try:
            if provider.readiness().ready:
                ready.add(provider.provider_id)
        except Exception:  # noqa: BLE001 - an unready provider can't run
            continue
    return ready


__all__ = [
    "ExternalNetworkBlocked",
    "NetworkGuard",
    "PROVIDER_DOUBLES",
    "RealProviderKeyPresent",
    "provider_keys_present",
    "ready_provider_ids",
    "refuse_real_provider_keys",
]
