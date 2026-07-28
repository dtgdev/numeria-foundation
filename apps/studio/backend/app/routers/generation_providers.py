"""`/api/generation-providers` (v0.96.0 -- "Creative Generation
Provider Framework").

    GET /api/generation-providers
        -- every known generation domain's resolved default provider
           (or "Not configured" if nothing registered supports it
           yet) plus the full list of registered providers and their
           capabilities. Read-only -- per spec, no provider editing
           from the Studio yet.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.models.generation_providers import GenerationProvidersResponse
from app.services.generation_providers_service import get_generation_providers

router = APIRouter(prefix="/api/generation-providers", tags=["generation-providers"])


@router.get("", response_model=GenerationProvidersResponse)
def get_generation_providers_endpoint() -> GenerationProvidersResponse:
    return get_generation_providers()
