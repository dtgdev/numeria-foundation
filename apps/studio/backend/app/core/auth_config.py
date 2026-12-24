"""How people sign in (Canon Write Access Hardening B1, plan §3.2 and §3.6).

Read from the ``auth:`` section of ``numeria.yaml``::

    auth:
      mode: id-only          # or: passkey
      rp_id: localhost       # multi-user only: the Studio's host name
      origins:               # multi-user only: its https origins
        - https://studio.example.org

* **Local mode** (the default, your own machine): passkeys belong to the
  site ``localhost`` and are accepted from the Studio's ``localhost``
  origins. ``mode: id-only`` (the default) keeps today's ID-only
  sign-in available beside passkeys; ``mode: passkey`` turns it off.
  Changing it is the owner's explicit configuration step (plan P2).
* **Multi-user mode** always requires passkeys and needs ``rp_id`` and
  https ``origins`` configured. It still refuses to start until B2 is in
  place (A8, :func:`app.core.cross_site.check_bind_address`).

An IP address can't own passkeys, so ``127.0.0.1`` origins are never
passkey origins.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from app.core import repository_root
from app.core.cross_site import MULTI_USER_ENV, allowed_origins

MODE_ID_ONLY = "id-only"
MODE_PASSKEY = "passkey"
LOCAL_RP_ID = "localhost"
RP_NAME = "Numeria Studio"


class AuthConfigurationError(RuntimeError):
    """``numeria.yaml``'s ``auth:`` section can't be used; the backend won't start."""


@dataclass(frozen=True)
class AuthConfig:
    mode: str
    rp_id: str
    origins: tuple[str, ...]
    multi_user: bool

    @property
    def id_only_allowed(self) -> bool:
        return not self.multi_user and self.mode == MODE_ID_ONLY


def _manifest(root: Path) -> dict:
    path = root / "numeria.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        return {}
    return data if isinstance(data, dict) else {}


def load_auth_config(root: Path | None = None, environ: dict[str, str] | None = None) -> AuthConfig:
    environ = os.environ if environ is None else environ
    root = repository_root() if root is None else root
    section = _manifest(root).get("auth") or {}
    if not isinstance(section, dict):
        raise AuthConfigurationError("numeria.yaml: `auth:` must be a mapping.")
    multi_user = bool(environ.get(MULTI_USER_ENV, "").strip())

    mode = str(section.get("mode") or MODE_ID_ONLY).strip()
    if mode not in (MODE_ID_ONLY, MODE_PASSKEY):
        raise AuthConfigurationError(
            f"numeria.yaml: auth.mode must be `{MODE_ID_ONLY}` or `{MODE_PASSKEY}`, not {mode!r}."
        )
    if multi_user:
        mode = MODE_PASSKEY

    if multi_user:
        rp_id = str(section.get("rp_id") or "").strip()
        origins = tuple(str(o).rstrip("/") for o in (section.get("origins") or []))
    else:
        rp_id = LOCAL_RP_ID
        origins = tuple(
            origin for origin in allowed_origins(environ)
            if urlsplit(origin).hostname == LOCAL_RP_ID
        )
    return AuthConfig(mode=mode, rp_id=rp_id, origins=origins, multi_user=multi_user)


def multi_user_auth_problems(config: AuthConfig) -> list[str]:
    """What B1 still needs before multi-user mode could start (empty when ready)."""

    problems: list[str] = []
    if not config.rp_id or config.rp_id == LOCAL_RP_ID:
        problems.append("auth.rp_id must name the Studio's host (not localhost)")
    if not config.origins:
        problems.append("auth.origins must list the Studio's https origins")
    for origin in config.origins:
        parts = urlsplit(origin)
        if parts.scheme != "https":
            problems.append(f"auth.origins entry {origin!r} must use https")
        elif not (parts.hostname == config.rp_id or (parts.hostname or "").endswith("." + config.rp_id)):
            problems.append(f"auth.origins entry {origin!r} is not on {config.rp_id!r}")
    return problems
