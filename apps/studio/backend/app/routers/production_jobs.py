"""Production Job API (v0.87.0 -- "Production Job Foundation").

    POST /api/productions/{production_id}/jobs
        -- create a job for `action_id` if it's registered and
           currently in `plan_production()`'s own `available_actions`.
           A repeated call with the same `idempotency_key` returns the
           original job instead of creating a duplicate. Records
           approval; executes nothing.

    GET /api/productions/{production_id}/jobs
        -- list every job recorded for this Production, oldest first.

    GET /api/production-jobs/{job_id}
        -- one job's detail.

    POST /api/production-jobs/{job_id}/cancel
        -- cancel a job that hasn't reached a terminal state.

Deliberately a distinct URL namespace from `/api/production-studio/...`
(status/plan) -- these are the release's own explicit API paths, and
jobs are a genuinely different resource than the read-only status
board.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.models.production_jobs import ProductionJobCreateRequest, ProductionJobResponse
from app.services.production_jobs_service import (
    ProductionJobsJobNotFoundError,
    ProductionJobsProductionNotFoundError,
    cancel_production_job,
    create_production_job,
    get_production_job,
    list_production_jobs,
)
from numeria_forge.production.errors import ErrorCode

router = APIRouter(tags=["production-jobs"])

#: `ACTION_BLOCKED`/`JOB_ALREADY_TERMINAL` are "the request is
#: well-formed but conflicts with the Production/job's current
#: state" -- 409. `ACTION_NOT_REGISTERED`/`ACTION_NOT_AVAILABLE` are
#: "the request itself is invalid" -- 400. `*_NOT_FOUND` -- 404.
_STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.PRODUCTION_NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorCode.ACTION_NOT_REGISTERED: status.HTTP_400_BAD_REQUEST,
    ErrorCode.ACTION_NOT_AVAILABLE: status.HTTP_400_BAD_REQUEST,
    ErrorCode.ACTION_BLOCKED: status.HTTP_409_CONFLICT,
    ErrorCode.JOB_NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorCode.JOB_ALREADY_TERMINAL: status.HTTP_409_CONFLICT,
}


def _http_error(code: ErrorCode, message: str) -> HTTPException:
    return HTTPException(
        status_code=_STATUS_BY_CODE.get(code, status.HTTP_400_BAD_REQUEST),
        detail={"code": code.value, "message": message},
    )


@router.post("/api/productions/{production_id}/jobs", response_model=ProductionJobResponse)
def create_production_job_endpoint(
    production_id: str, body: ProductionJobCreateRequest
) -> ProductionJobResponse:
    try:
        return create_production_job(
            production_id,
            body.action_id,
            idempotency_key=body.idempotency_key,
            approved_by=body.approved_by,
            note=body.note,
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
