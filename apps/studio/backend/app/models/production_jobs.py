"""Request/response models for the Production Job API (v0.87.0 --
"Production Job Foundation"; extended in v0.88.0 -- "Job Processing";
extended in v0.92.0 -- "Parameterized Production Actions"). Lives
under `/api/productions/...` and `/api/production-jobs/...` -- a
distinct resource namespace from `/api/production-studio/...`
(status/plan), matching the release's own explicit API paths.

No new HTTP endpoints in v0.88.0 -- the worker is a standalone process
(`forge production worker run`), not something the Studio triggers
over HTTP. This release only extends the existing job response shape
so the Studio can *observe* what the worker already did: the
claim/lease fields a claimed-or-later job now carries, and the
attempt history a processed job has accumulated.

v0.92.0 adds one new field (`parameters`, on both the create request
and the job response) and one new GET endpoint's response shape
(`ParameterizedActionTargetResponse`) -- everything else here is
unchanged.
"""

from __future__ import annotations

from pydantic import BaseModel


class ProductionJobCreateRequest(BaseModel):
    action_id: str
    idempotency_key: str | None = None
    #: Ignored (A7): the job is recorded as approved by the signed-in session.
    approved_by: str | None = None
    note: str | None = None
    #: v0.92.0 -- populated only for a parameterized `action_id`
    #: (`artwork.generate`, `voice.generate`); the exact `{parameter_
    #: name: entity_id}` mapping, e.g. `{"artwork_id":
    #: "NUM-ARTWORK-000001"}`. `None`/omitted for every classic
    #: action_id, unchanged from v0.87.0. Validated server-side by
    #: `numeria_forge.production.parameters.validate_parameters()`
    #: before a job is ever created -- this request field is never
    #: trusted as-is.
    parameters: dict[str, str] | None = None


class ParameterizedActionTargetResponse(BaseModel):
    """One row of `GET /api/productions/{id}/parameterized-actions/
    {action_type}/targets` (v0.92.0) -- an entity currently eligible
    to be the target of `action_type` for this Production, for the
    Studio's own target picker. Field-for-field
    `numeria_forge.production.parameters.EligibleTarget`.

    `status_summary`/`take_count`/`last_generated_at` (v0.93.1) let
    the picker show a target's current take state -- "Published",
    "Approved, not yet published", "2 draft takes, none approved", or
    "No take generated yet" -- before a producer queues another
    generation."""

    id: str
    label: str
    status_summary: str
    take_count: int
    last_generated_at: str | None = None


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
    #: v0.92.0 -- `None` for every classic job; the validated target
    #: mapping for a parameterized one. See `ProductionJobCreateRequest.
    #: parameters` above.
    parameters: dict[str, str] | None = None
