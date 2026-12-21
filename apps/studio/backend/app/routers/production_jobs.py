"""Production Job API (v0.87.0 -- "Production Job Foundation";
extended in v0.92.0 -- "Parameterized Production Actions").

    POST /api/productions/{production_id}/jobs
        -- create a job for `action_id` if it's registered and
           currently in `plan_production()`'s own `available_actions`
           (or, for a parameterized `action_id` like `artwork.
           generate`, if `body.parameters`' target entity passes
           `validate_parameters()` -- see v0.92.0 below). A repeated
           call with the same `idempotency_key` returns the original
           job instead of creating a duplicate. Records approval;
           executes nothing.

    GET /api/productions/{production_id}/jobs
        -- list every job recorded for this Production, oldest first.

    GET /api/production-jobs/{job_id}
        -- one job's detail.

    POST /api/production-jobs/{job_id}/cancel
        -- cancel a job that hasn't reached a terminal state.

    GET /api/productions/{production_id}/parameterized-actions/{action_type}/targets
        -- v0.92.0: every entity currently eligible to be
           `action_type`'s target for this Production (e.g. every
           `Artwork` an `artwork.generate` job could validly name) --
           read-only, queues nothing, for the Studio's own target
           picker.

Deliberately a distinct URL namespace from `/api/production-studio/...`
(status/plan) -- these are the release's own explicit API paths, and
jobs are a genuinely different resource than the read-only status
board.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.models.production_jobs import (
    ParameterizedActionTargetResponse,
    ProductionJobCreateRequest,
    ProductionJobResponse,
)
from app.services.production_jobs_service import (
    ProductionJobsJobNotFoundError,
    ProductionJobsProductionNotFoundError,
    cancel_production_job,
    create_production_job,
    get_production_job,
    list_parameterized_action_targets,
    list_production_jobs,
)
from numeria_forge.production.errors import ErrorCode
from app.core.canon_guard import canon_write_guard, guarded_actor

router = APIRouter(tags=["production-jobs"])

#: `ACTION_BLOCKED`/`JOB_ALREADY_TERMINAL`/
#: `IDEMPOTENCY_KEY_PARAMETER_MISMATCH` are "the request is
#: well-formed but conflicts with the Production/job's current
#: state" -- 409. `ACTION_NOT_REGISTERED`/`ACTION_NOT_AVAILABLE`/
#: `ACTION_NOT_PARAMETERIZED`/`PARAMETER_MISSING`/`PARAMETER_UNKNOWN`/
#: `PARAMETER_ENTITY_INELIGIBLE` are "the request itself is invalid"
#: -- 400. `*_NOT_FOUND` -- 404. `PARAMETER_ENTITY_NOT_FOUND` is also
#: 404 -- the request named a specific entity that doesn't exist,
#: same shape as any other "no X found with id Y" lookup failure in
#: this API.
_STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.PRODUCTION_NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorCode.ACTION_NOT_REGISTERED: status.HTTP_400_BAD_REQUEST,
    ErrorCode.ACTION_NOT_AVAILABLE: status.HTTP_400_BAD_REQUEST,
    ErrorCode.ACTION_BLOCKED: status.HTTP_409_CONFLICT,
    ErrorCode.JOB_NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorCode.JOB_ALREADY_TERMINAL: status.HTTP_409_CONFLICT,
    #: v0.92.0 -- "Parameterized Production Actions".
    ErrorCode.ACTION_NOT_PARAMETERIZED: status.HTTP_400_BAD_REQUEST,
    ErrorCode.PARAMETER_MISSING: status.HTTP_400_BAD_REQUEST,
    ErrorCode.PARAMETER_UNKNOWN: status.HTTP_400_BAD_REQUEST,
    ErrorCode.PARAMETER_ENTITY_NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorCode.PARAMETER_ENTITY_INELIGIBLE: status.HTTP_400_BAD_REQUEST,
    ErrorCode.IDEMPOTENCY_KEY_PARAMETER_MISMATCH: status.HTTP_409_CONFLICT,
}


def _http_error(code: ErrorCode, message: str) -> HTTPException:
    return HTTPException(
        status_code=_STATUS_BY_CODE.get(code, status.HTTP_400_BAD_REQUEST),
        detail={"code": code.value, "message": message},
    )


@router.post("/api/productions/{production_id}/jobs", dependencies=[canon_write_guard("media.generate")], response_model=ProductionJobResponse)
def create_production_job_endpoint(
    production_id: str, body: ProductionJobCreateRequest, actor: str = Depends(guarded_actor)
) -> ProductionJobResponse:
    try:
        return create_production_job(
            production_id,
            body.action_id,
            idempotency_key=body.idempotency_key,
            # A7: the request body never names the actor; the guard's session
            # identity (local-unverified in Goal A) is recorded instead.
            approved_by=actor,
            note=body.note,
            parameters=body.parameters,
        )
    except ProductionJobsProductionNotFoundError as error:
        raise _http_error(error.code, str(error)) from error


@router.get("/api/productions/{production_id}/jobs", response_model=list[ProductionJobResponse])
def list_production_jobs_endpoint(production_id: str) -> list[ProductionJobResponse]:
    return list_production_jobs(production_id)


@router.get("/api/production-jobs/{job_id}", response_model=ProductionJobResponse)
def get_production_job_endpoint(job_id: str) -> ProductionJobResponse:
    try:
        return get_production_job(job_id)
    except ProductionJobsJobNotFoundError as error:
        raise _http_error(error.code, str(error)) from error


@router.post("/api/production-jobs/{job_id}/cancel", response_model=ProductionJobResponse)
def cancel_production_job_endpoint(job_id: str) -> ProductionJobResponse:
    try:
        return cancel_production_job(job_id)
    except ProductionJobsJobNotFoundError as error:
        raise _http_error(error.code, str(error)) from error


@router.get(
    "/api/productions/{production_id}/parameterized-actions/{action_type}/targets",
    response_model=list[ParameterizedActionTargetResponse],
)
def list_parameterized_action_targets_endpoint(
    production_id: str, action_type: str
) -> list[ParameterizedActionTargetResponse]:
    try:
        return list_parameterized_action_targets(production_id, action_type)
    except ProductionJobsProductionNotFoundError as error:
        raise _http_error(error.code, str(error)) from error
