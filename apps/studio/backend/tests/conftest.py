"""Shared backend test fixtures (canon-write-integrity §8)."""

from __future__ import annotations

from pathlib import Path

import pytest

import synthetic_foundation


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
    """``signed_in(client, user_id, workspace)``: sign ``client`` in and send the workspace header (D11)."""

    def _sign_in(client, user_id: str = synthetic_foundation.FIX_OWNER, workspace: str | None = synthetic_foundation.FIX_WORKSPACE):
        response = client.post("/api/auth/login", json={"identifier": user_id})
        assert response.status_code == 200, response.text
        # The session cookie is Secure; TestClient talks plain http, so carry it explicitly.
        from app.services.session import SESSION_COOKIE_NAME

        token = response.cookies.get(SESSION_COOKIE_NAME)
        assert token
        client.cookies.set(SESSION_COOKIE_NAME, token)
        if workspace:
            client.headers["X-Numeria-Workspace"] = workspace
        return client

    return _sign_in
