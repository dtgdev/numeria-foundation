"""`/api/dashboard` (v1.10.0 -- "Universe Dashboard Experience
Redesign").

    GET /api/dashboard/health
        -- live, read-only Universe Health: score, severity counts,
           a six-dimension breakdown, and findings grouped by owning
           entity type. See `app/services/dashboard_service.py`'s
           docstring for why this differs from the compile-gated
           `GET /api/.../diagnostics`.

Deliberately no other endpoints: Production Journey, Current
Productions, and Recommended Next Actions are all already served by
`production_studio` (`GET /api/production-studio/productions/{id}/
status` and `.../plan`) plus the client-side entity graph -- the same
"no new read endpoint, the graph already has it" convention this
codebase has used since `bookProfile.ts`/`animationProfile.ts`.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.models.dashboard import DashboardHealthResponse
from app.services.dashboard_service import get_universe_health

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/health", response_model=DashboardHealthResponse)
def get_health_endpoint() -> DashboardHealthResponse:
    return get_universe_health()
