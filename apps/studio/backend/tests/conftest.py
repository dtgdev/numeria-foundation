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
