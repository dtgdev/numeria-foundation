"""`/api/generation/providers/{domain}` (v1.6.3 -- "Real Provider
Readiness").

    GET /api/generation/providers/{domain}
        -- every registered provider supporting `domain`'s own
           readiness (registered/enabled/credentials/configuration/
           ready), plus which one -- if any -- would actually be used
           by default right now. Read-only, exactly like the
           pre-existing `/api/generation-providers` dashboard this
           endpoint sits alongside; this one answers a narrower,
           domain-scoped, readiness-first question ("can Artwork
           generation actually use a real provider right now, and if
           not, why not?") rather than that page's broader "what's
           registered across every domain" overview.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.models.generation_readiness import ProviderReadinessReportResponse
from app.services.generation_readiness_service import (
    UnknownGenerationDomainError,
    get_provider_readiness,
)

router = APIRouter(prefix="/api/generation/providers", tags=["generation-readiness"])


@router.get("/{domain}", response_model=ProviderReadinessReportResponse)
def get_provider_readiness_endpoint(domain: str) -> ProviderReadinessReportResponse:
    try:
        return get_provider_readiness(domain)
    except UnknownGenerationDomainError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
