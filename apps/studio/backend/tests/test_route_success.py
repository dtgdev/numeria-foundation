"""Every Canon-writing route succeeds for the capable role (Canon Write
Access Hardening §5.1 item 5).

Walks all 73 Appendix A routes in dependency order as the signed-in
synthetic owner, with valid bodies, through the real Canon write guard
and cross-site check. Each step asserts the route's success status, the
result it returns, and that the Canon test root changed; see
``route_success_steps.py``. Paid providers are never involved: generation
runs on the placeholder doubles, and the C4 network guard is active.
Synthetic data only, under the OS temp folder.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import route_success_steps as steps
import synthetic_foundation as fx
from app.core.route_registry import CANON_WRITING
from app.main import app


@pytest.fixture(scope="module")
def ctx(tmp_path_factory) -> dict:
    from app.core import CANON_ROOT_ENV
    from app.services import GraphService
    from app.services.compiler_service import CompilerService
    from app.services.session import SESSION_COOKIE_NAME

    root = fx.build(tmp_path_factory.mktemp("route-success") / "fix-repo", with_git=True)
    steps.seed(root)
    steps.CALLED.clear()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(CANON_ROOT_ENV, str(root))
        GraphService.graph.cache_clear()
        CompilerService._clear_knowledge_model_cache()
        client = TestClient(app)
        login = client.post("/api/auth/login", json={"identifier": fx.FIX_OWNER})
        assert login.status_code == 200, login.text
        client.cookies.set(SESSION_COOKIE_NAME, login.cookies.get(SESSION_COOKIE_NAME))
        yield {"root": root, "client": client}
    GraphService.graph.cache_clear()
    CompilerService._clear_knowledge_model_cache()


@pytest.mark.parametrize("number,run", steps.STEPS, ids=[f"route-{n}" for n, _ in steps.STEPS])
def test_route_succeeds_for_the_owner(ctx: dict, number: int, run) -> None:
    run(ctx)


def test_every_canon_writing_route_was_made_to_succeed(ctx: dict) -> None:
    assert sorted(set(steps.CALLED)) == sorted(r.number for r in CANON_WRITING)
