"""Request/response models for the Production Job API (v0.87.0 --
"Production Job Foundation"; extended in v0.88.0 -- "Job Processing").
Lives under `/api/productions/...` and `/api/production-jobs/...` -- a
distinct resource namespace from `/api/production-studio/...`
(status/plan), matching the release's own explicit API paths.

No new HTTP endpoints in v0.88.0 -- the worker is a standalone process
(`forge production worker run`), not something the Studio triggers
over HTTP. This release only extends the existing job response shape
so the Studio can *observe* what the worker already did: the
claim/lease fields a claimed-or-later job now carries, and the
attempt history a processed job has accumulated.
"""

from __future__ import annotations

from pydantic import BaseModel


class ProductionJobCreateRequest(BaseModel):
    action_id: str
    idempotency_key: str | None = None
    approved_by: str | None = None
    note: str | None = None


class ProductionJobAttemptResponse(BaseModel):
    attempt_id: str
    attempt_number: int
    status: str
    started_at: str
    finished_at: str | None
    error_code: str | None
    error_message: str | None
    #: v0.88.0 shape: {"placeholder": true, "outcome": ..., "message": ...}.
    #: v0.89.0 extends this for the two actions with a real handler
    #: (review_animation, export_reel): {"placeholder": false,
    #: "outcome": ..., "message": ..., "changed_entity_ids": [...],
    #: "created_entity_ids": [...], "artifact_paths": [...]}. Left as a
    #: plain dict rather than a stricter nested model -- the shape is
    #: still evolving per-action as more real handlers are added, and
    #: numeria_forge.production.handlers.HandlerResult.to_dict() is the
    #: one place that actually defines it.
    result: dict | None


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
    claimed_by: str | None
    claimed_at: str | None
    lease_expires_at: str | None
    attempt_count: int
    attempts: list[ProductionJobAttemptResponse]
