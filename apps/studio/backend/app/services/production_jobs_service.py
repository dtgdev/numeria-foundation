"""Backend for the Production Job API (v0.87.0 -- "Production Job
Foundation"). Thin wrapper over `numeria_forge.production`'s own
`create_job`/`list_jobs`/`get_job`/`cancel_job` -- the same "package
does the work" convention every prior `*_service.py` in this backend
already follows for `numeria_forge.production`'s other entry points
(`resolve_production`, `plan_production`).

No acting-user/session integration in this release: `approved_by`
defaults to a generic caller identity if the client doesn't supply
one. This is deliberately narrower than the v0.81.0/v0.83.0
Permissions/Authentication system -- the spec for this release only
asks that approval be *recorded* (attribution for audit purposes),
not that job creation be access-controlled. A later release can wire
the session-derived actor in without reshaping `ProductionJob` itself.
"""

from __future__ import annotations

from numeria_forge.knowledge import CanonicalKnowledgeModel
from numeria_forge.production import cancel_job as _cancel_job
from numeria_forge.production import create_job as _create_job
from numeria_forge.production import get_job as _get_job
from numeria_forge.production import list_attempts as _list_attempts
from numeria_forge.production import list_eligible_targets as _list_eligible_targets
from numeria_forge.production import list_jobs as _list_jobs
from numeria_forge.production import operational_root as _operational_root
from numeria_forge.production.errors import ErrorCode, ProductionJobError

from app.core import repository_root
from app.models.production_jobs import (
    ParameterizedActionTargetResponse,
    ProductionJobAttemptResponse,
    ProductionJobResponse,
)

_DEFAULT_APPROVER = "studio-user"


class ProductionJobsProductionNotFoundError(LookupError):
    """`production_id` doesn't resolve, or `action_id` isn't a valid
    action for it right now (not registered, not available, or
    blocked). Carries the original `ErrorCode` so the router can pick
    the right HTTP status."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        self.code = code
        super().__init__(message)


class ProductionJobsJobNotFoundError(LookupError):
    def __init__(self, code: ErrorCode, message: str) -> None:
        self.code = code
        super().__init__(message)


def _knowledge_root():
    return repository_root() / "knowledge"


def _reels_root():
    return repository_root() / "build" / "reels"


def _music_root():
    return repository_root() / "music"


def _op_root():
    return _operational_root(repository_root())


def _to_attempt_response(attempt) -> ProductionJobAttemptResponse:
    return ProductionJobAttemptResponse(
        attempt_id=attempt.attempt_id,
        attempt_number=attempt.attempt_number,
        status=attempt.status.value,
        started_at=attempt.started_at,
        finished_at=attempt.finished_at,
        error_code=attempt.error_code,
        error_message=attempt.error_message,
        result=attempt.result,
    )


def _to_response(job) -> ProductionJobResponse:
    # v0.88.0: attempt history is fetched alongside every job response
    # (jobs and job detail alike) so the Studio can show worker
    # processing history without a second endpoint -- list_attempts()
    # is a cheap glob over `var/production-jobs/attempts/`, not a
    # second source of truth to keep in sync.
    attempts = _list_attempts(_op_root(), job.job_id)
    return ProductionJobResponse(
        job_id=job.job_id,
        production_id=job.production_id,
        action_id=job.action_id,
        action_label=job.action_label,
        status=job.status.value,
        idempotency_key=job.idempotency_key,
        approved_by=job.approval.approved_by,
        approved_at=job.approval.approved_at,
        note=job.approval.note,
        reason=job.reason,
        created_at=job.created_at,
        updated_at=job.updated_at,
        claimed_by=job.claimed_by,
        claimed_at=job.claimed_at,
        lease_expires_at=job.lease_expires_at,
        attempt_count=job.attempt_count,
        attempts=[_to_attempt_response(attempt) for attempt in attempts],
        parameters=job.parameters,
    )


def create_production_job(
    production_id: str,
    action_id: str,
    *,
    idempotency_key: str | None,
    approved_by: str | None,
    note: str | None,
    parameters: dict[str, str] | None = None,
) -> ProductionJobResponse:
    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())
    try:
        job = _create_job(
            production_id,
            action_id,
            query=model.query,
            compiled_root=_reels_root(),
            music_root=_music_root(),
            operational_root=_op_root(),
            approved_by=approved_by or _DEFAULT_APPROVER,
            idempotency_key=idempotency_key,
            note=note,
            parameters=parameters,
        )
    except ProductionJobError as error:
        raise ProductionJobsProductionNotFoundError(error.code, error.message) from error
    return _to_response(job)


def list_parameterized_action_targets(
    production_id: str, action_type: str
) -> list[ParameterizedActionTargetResponse]:
    """v0.92.0 -- the Studio's own target-picker data source: every
    entity currently eligible to be `action_type`'s target for
    `production_id`, computed fresh from Canon (never cached). Thin
    wrapper over `numeria_forge.production.list_eligible_targets()`,
    matching the "package does the work" convention every other
    function in this module already follows."""

    model = CanonicalKnowledgeModel.build_from_root(_knowledge_root())
    try:
        targets = _list_eligible_targets(action_type, production_id, query=model.query)
    except ProductionJobError as error:
        raise ProductionJobsProductionNotFoundError(error.code, error.message) from error
    return [
        ParameterizedActionTargetResponse(
            id=t.id,
            label=t.label,
            status_summary=t.status_summary,
            take_count=t.take_count,
            last_generated_at=t.last_generated_at,
        )
        for t in targets
    ]


def list_production_jobs(production_id: str) -> list[ProductionJobResponse]:
    jobs = _list_jobs(_op_root(), production_id=production_id)
    return [_to_response(job) for job in jobs]


def get_production_job(job_id: str) -> ProductionJobResponse:
    job = _get_job(_op_root(), job_id)
    if job is None:
        raise ProductionJobsJobNotFoundError(
            ErrorCode.JOB_NOT_FOUND, f"no job found with id '{job_id}'"
        )
    return _to_response(job)


def cancel_production_job(job_id: str) -> ProductionJobResponse:
    try:
        job = _cancel_job(_op_root(), job_id)
    except ProductionJobError as error:
        raise ProductionJobsJobNotFoundError(error.code, error.message) from error
    return _to_response(job)
