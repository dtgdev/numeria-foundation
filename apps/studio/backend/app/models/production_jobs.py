"""Request/response models for the Production Job API (v0.87.0 --
"Production Job Foundation"). Lives under `/api/productions/...` and
`/api/production-jobs/...` -- a distinct resource namespace from
`/api/production-studio/...` (status/plan), matching the release's
own explicit API paths.
"""

from __future__ import annotations

from pydantic import BaseModel


class ProductionJobCreateRequest(BaseModel):
    action_id: str
    idempotency_key: str | None = None
    approved_by: str | None = None
    note: str | None = None


class ProductionJobResponse(BaseModel):
    job_id: str
    production_id: str
    action_id: str
    action_label: str
    status: str
    idempotency_key: str | None
    approved_by: str
    approved_at: str
    note: str | None
    reason: str
    created_at: str
    updated_at: str
