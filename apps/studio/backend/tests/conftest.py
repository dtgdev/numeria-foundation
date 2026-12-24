"""Shared backend test fixtures (canon-write-integrity §8; Canon Write
Access Hardening A3 and C4).

* **No spending (C4):** a run with a real provider key fails at start-up;
  the Anthropic client is replaced by a local stand-in
  (``numeria_forge.testing.ai_double``) for the whole run;
  the backend's ``.env`` is never loaded in tests; every non-loopback
  connection or DNS lookup is blocked, and each test asserts it contacted
  no external host.
* **The Studio's request shape (A3):** every ``TestClient`` defaults to the
  backend's loopback address and sends what the Studio sends on every
  call -- an allowed ``Origin`` and ``X-Numeria-Request: 1``. Cross-site
  tests override these explicitly.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

# Before anything imports app.main: never load the backend's .env (it may
# hold the owner's real API key).
os.environ["NUMERIA_NO_DOTENV"] = "1"

from numeria_forge.testing import ai_double  # noqa: E402
from numeria_forge.testing.no_spend import NetworkGuard, refuse_real_provider_keys  # noqa: E402

# C4: every `import anthropic` in the Studio's AI services gets the local
# stand-in, never the real SDK, for the whole run.
ai_double.install()
from starlette.testclient import TestClient as _StarletteTestClient  # noqa: E402

import synthetic_foundation  # noqa: E402

STUDIO_BASE_URL = "http://127.0.0.1:8001"
STUDIO_ORIGIN = "http://127.0.0.1:5173"
STUDIO_HEADERS = {"Origin": STUDIO_ORIGIN, "X-Numeria-Request": "1"}

_original_init = _StarletteTestClient.__init__


def _studio_client_init(self, app, base_url: str = STUDIO_BASE_URL, *args, headers=None, **kwargs):
    merged = dict(STUDIO_HEADERS)
    merged.update(headers or {})
    _original_init(self, app, base_url, *args, headers=merged, **kwargs)


_StarletteTestClient.__init__ = _studio_client_init

_NETWORK = NetworkGuard()


def pytest_configure(config: pytest.Config) -> None:
    try:
        refuse_real_provider_keys()
    except RuntimeError as error:
        raise pytest.UsageError(str(error)) from error
    _NETWORK.install()


def pytest_unconfigure(config: pytest.Config) -> None:
    _NETWORK.uninstall()


@pytest.fixture(autouse=True)
def _no_external_provider_contacted():
    """C4: every test asserts it contacted no external host, and that no
    provider key appeared (for example from a .env file) while it ran."""

    _NETWORK.take()
    yield
    attempts = _NETWORK.take()
    assert not attempts, f"This test tried to contact external hosts (C4): {attempts}"
    refuse_real_provider_keys()


@pytest.fixture
def synthetic_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the Studio at a fresh synthetic foundation under tmp_path.

    Everything the app reads or writes -- Canon records, the reservation
    ledger, build output -- then stays inside the temp root, never the
    real checkout.
    """

    from app.core import CANON_ROOT_ENV
    from app.services import GraphService
    from app.services.compiler_service import CompilerService

    root = synthetic_foundation.build(tmp_path / "fix-repo", with_git=True)
    monkeypatch.setenv(CANON_ROOT_ENV, str(root))
    GraphService.graph.cache_clear()
    CompilerService._clear_knowledge_model_cache()
    yield root
    GraphService.graph.cache_clear()
    CompilerService._clear_knowledge_model_cache()


_REPOSITORY = Path(__file__).resolve().parents[4]


def _real_canon_state() -> str:
    import subprocess

    result = subprocess.run(
        ["git", "-C", str(_REPOSITORY), "status", "--porcelain", "--untracked-files=all", "--", "knowledge", "canon-integrity/ledger.tsv", "canon-integrity/baseline.tsv"],
        capture_output=True,
        text=True,
        env={"GIT_OPTIONAL_LOCKS": "0", "PATH": "/usr/bin:/bin:/usr/local/bin"},
    )
    ledger = _REPOSITORY / "canon-integrity" / "ledger.tsv"
    return result.stdout + (ledger.read_text() if ledger.is_file() else "")


@pytest.fixture(autouse=True)
def _real_canon_untouched():
    """Fail any test that changes the real checkout's Canon or ledger (§8.2)."""

    before = _real_canon_state()
    yield
    assert _real_canon_state() == before, (
        "This test changed the real repository's knowledge/ or ledger; "
        "use the synthetic_repo fixture."
    )


@pytest.fixture
def signed_in():
    """``signed_in(client, user_id)``: sign ``client`` in as a synthetic user.

    ``workspace`` is accepted for older callers and ignored: Canon-write
    permission now comes from the configured governing workspace (A1, D13),
    not a client header.
    """

    def _sign_in(client, user_id: str = synthetic_foundation.FIX_OWNER, workspace: str | None = synthetic_foundation.FIX_WORKSPACE):
        response = client.post("/api/auth/login", json={"identifier": user_id})
        assert response.status_code == 200, response.text
        # The session cookie is Secure; TestClient talks plain http, so carry it explicitly.
        from app.services.session import SESSION_COOKIE_NAME

        # B1: the session cookie is on Path=/api; the response also clears
        # the pre-B1 cookie on "/", so pick the one that sets a token.
        token = next(
            header.split(";", 1)[0].split("=", 1)[1]
            for header in response.headers.get_list("set-cookie")
            if header.startswith(f"{SESSION_COOKIE_NAME}=") and "Path=/api" in header
        )
        assert token
        client.cookies.set(SESSION_COOKIE_NAME, token)
        return client

    return _sign_in
