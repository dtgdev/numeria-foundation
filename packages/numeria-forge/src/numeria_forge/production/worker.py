"""`numeria_forge.production.worker` -- Job Processing (v0.88.0).

```
v0.87.0                         v0.88.0
Create and persist         ->   Claim, revalidate, and
valid approved jobs             process jobs
```

Claims a queued job, revalidates it, and runs a normalized
*placeholder* execution -- no real animation/artwork/voice/publishing
handler exists yet; that's the release after this one. What this
release actually proves is the claim -> revalidate -> run lifecycle
itself: that two workers can never both claim the same job, that a
crashed worker's claim eventually gets recovered, and -- the single
most important rule this release is built around -- that a job's
action is *always* re-checked against a freshly re-resolved Production
and a freshly re-planned status board before it's ever allowed to run:

    production = resolve_production(...)
    plan = plan_production(production)

happens again, fresh, every single time, immediately before a job
moves from `claimed` to `running`. A job queued five minutes ago may
no longer describe a valid action -- the Canon could have changed in
the meantime. This is what keeps the worker from ever executing a
stale or duplicate action.

## Durable queue ordering

Not a separate index: `jobs.list_jobs()`'s own stable
`(created_at, job_id)` sort *is* the queue order -- durable because
it's derived from each job record's own persisted fields, not a
second piece of state that could drift out of sync with the jobs
themselves.

## Atomic claiming

One exclusive-create marker file per job, `claims/<job_id>.claim.json`,
written with `os.O_CREAT | os.O_EXCL`. Two processes racing to create
the same path can never both succeed -- the OS guarantees exactly one
winner, the same primitive real lockfile-based systems rely on. The
loser moves on to the next queued candidate rather than giving up.

## Leases and abandoned-claim recovery

A successful claim stamps `lease_expires_at = now + lease_seconds` on
the job. Nothing in this release renews a lease mid-processing (no
heartbeat -- explicitly out of scope); a lease is a timeout, not a
live signal. `recover_abandoned_claims()` scans every `claimed` job,
and any whose lease has expired -- meaning the worker that claimed it
presumably crashed or hung -- is returned to `queued` (its stale claim
marker deleted) so another worker can pick it up. Every `process_one()`
call runs recovery first, before attempting a new claim.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.production.attempts import AttemptStatus, ProductionJobAttempt, save_attempt
from numeria_forge.production.errors import ErrorCode, ProductionJobError
from numeria_forge.production.handlers import (
    HandlerContext,
    ProductionActionHandlerError,
    get_handler,
)
from numeria_forge.production.jobs import JobStatus, ProductionJob, get_job, list_jobs, write_job
from numeria_forge.production.parameters import is_parameterized_action_type, validate_parameters
from numeria_forge.production.planner import build_plan
from numeria_forge.production.resolver import ProductionResolutionError, resolve_production


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _add_seconds(iso: str, seconds: float) -> str:
    return (datetime.fromisoformat(iso) + timedelta(seconds=seconds)).isoformat()


def _claims_dir(op_root: Path) -> Path:
    return op_root / "claims"


def _claim_path(op_root: Path, job_id: str) -> Path:
    return _claims_dir(op_root) / f"{job_id}.claim.json"


def _try_claim(op_root: Path, job_id: str, worker_id: str, now: str) -> bool:
    """`True` iff *this call* created the claim marker -- i.e., this
    worker won the race. `os.O_EXCL` is what makes it atomic: if the
    file already exists, `os.open` raises `FileExistsError` instead of
    truncating it, so two concurrent callers can never both believe
    they created it."""

    directory = _claims_dir(op_root)
    directory.mkdir(parents=True, exist_ok=True)
    path = _claim_path(op_root, job_id)
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"worker_id": worker_id, "claimed_at": now}, handle)
    return True


def _release_claim(op_root: Path, job_id: str) -> None:
    _claim_path(op_root, job_id).unlink(missing_ok=True)


def claim_next_job(
    op_root: Path,
    *,
    worker_id: str,
    lease_seconds: float = 300.0,
    production_id: str | None = None,
) -> ProductionJob | None:
    """Atomically claim the oldest `QUEUED` job (optionally scoped to
    one Production). Returns `None` if nothing is claimable -- either
    the queue is empty, or every queued job was already claimed by
    another worker between this call's own candidate snapshot and its
    claim attempts (in which case this function tries the next
    candidate in order, not just the first)."""

    candidates = list_jobs(op_root, production_id=production_id, status=JobStatus.QUEUED)

    for candidate in candidates:
        now = _now()
        if not _try_claim(op_root, candidate.job_id, worker_id, now):
            continue

        # Re-read after winning the claim marker: closes the narrow
        # window where the job was cancelled between the candidate
        # snapshot above and this exact moment. Not a full transaction
        # -- just a cheap, correct re-check using the same storage.
        fresh = get_job(op_root, candidate.job_id)
        if fresh is None or fresh.status != JobStatus.QUEUED:
            _release_claim(op_root, candidate.job_id)
            continue

        lease_expires_at = _add_seconds(now, lease_seconds)
        claimed = replace(
            fresh,
            status=JobStatus.CLAIMED,
            claimed_by=worker_id,
            claimed_at=now,
            lease_expires_at=lease_expires_at,
            updated_at=now,
        )
        write_job(op_root, claimed)
        return claimed

    return None


def recover_abandoned_claims(op_root: Path, *, now: str | None = None) -> tuple[ProductionJob, ...]:
    """Every `CLAIMED` job whose lease has expired is returned to
    `QUEUED` (its stale claim marker removed) so it re-enters the pool
    for any worker to claim -- including, potentially, the same one
    that abandoned it. No penalty, no backoff, no attempt-count check
    here: retry policy is explicitly out of this release's scope."""

    current = now or _now()
    recovered: list[ProductionJob] = []
    for job in list_jobs(op_root, status=JobStatus.CLAIMED):
        if job.lease_expires_at is None or job.lease_expires_at > current:
            continue
        _release_claim(op_root, job.job_id)
        requeued = replace(
            job,
            status=JobStatus.QUEUED,
            claimed_by=None,
            claimed_at=None,
            lease_expires_at=None,
            updated_at=current,
        )
        write_job(op_root, requeued)
        recovered.append(requeued)
    return tuple(recovered)


def execute_placeholder(job: ProductionJob) -> dict[str, Any]:
    """The only "handler" that exists in this release: deterministic,
    always succeeds, does no real work. A future release wires real
    animation/artwork/voice/publishing handlers in behind this same
    call site -- this release's whole point is proving the claim ->
    revalidate -> run lifecycle is sound before any of them exist."""

    return {
        "placeholder": True,
        "outcome": "succeeded",
        "message": f"Placeholder execution for '{job.action_id}' -- no real handler wired yet.",
    }


def _finish(
    job: ProductionJob,
    attempt: ProductionJobAttempt,
    op_root: Path,
    *,
    outcome: JobStatus,
    result: dict[str, Any],
) -> ProductionJob:
    finished_at = _now()
    completed_attempt = replace(attempt, status=AttemptStatus.SUCCEEDED, finished_at=finished_at, result=result)
    save_attempt(op_root, completed_attempt)
    final_job = replace(job, status=outcome, updated_at=finished_at, attempt_count=attempt.attempt_number)
    write_job(op_root, final_job)
    _release_claim(op_root, job.job_id)
    return final_job


def revalidate_and_run(
    job: ProductionJob,
    *,
    query: KnowledgeQuery,
    compiled_root: Path,
    music_root: Path | None,
    operational_root: Path,
    knowledge_root: Path | None = None,
) -> ProductionJob:
    """The one rule this whole release is built around: re-resolve and
    re-plan the Production fresh, right here, before this job is ever
    allowed to move from `claimed` to `running`. `query` must itself
    be built fresh by the caller immediately before this call (see
    `process_one()`) -- passing in a `KnowledgeQuery` built minutes
    earlier at claim time would defeat the entire point.

    Three outcomes, all recorded as one attempt:

    - The Production no longer resolves at all, or `job.action_id` is
      no longer part of the fresh plan's `available_actions` -- the
      job is `SUPERSEDED`. Something else already made this request
      moot.
    - `job.action_id` is now in the fresh plan's `blocked_actions` --
      the job is `BLOCKED`, carrying the planner's own current
      blocking reason.
    - `job.action_id` is still available -- the job moves to
      `RUNNING`, `execute_placeholder()` runs, and the job finishes
      `SUCCEEDED`.

    `knowledge_root` (v0.92.0) is `None` for every classic job -- only
    a parameterized handler (`artwork.generate`/`voice.generate`)
    needs it, to call `generate_take()` against the real Canon root
    (distinct from `compiled_root`, which is the *reels* output
    directory, not Canon). Threaded straight through to
    `HandlerContext` unchanged; this function itself never reads
    Canon files directly.

    v0.92.0 also adds one revalidation branch, taken instead of (never
    in addition to) the `blocked`/`available` plan-membership check
    above: if `job.action_id` names a parameterized action
    (`production.parameters.is_parameterized_action_type()`), that
    action was never a member of `plan.available_actions` in the first
    place (see `production.parameters`'s own module docstring for why)
    -- so the plan-membership check below would always incorrectly
    mark it `SUPERSEDED`. Instead, `validate_parameters()` is re-run
    fresh, right here, against the current Canon -- the exact same
    "always revalidate against current state" rule the classic path
    already follows, just checked via entity eligibility instead of
    plan membership. A validation failure (the target was edited out
    of the Production's Book, deleted, or otherwise no longer
    eligible) becomes `SUPERSEDED` with the validation error as the
    message; success proceeds straight to `RUNNING` + handler lookup,
    identically to the classic path.
    """

    attempt_number = job.attempt_count + 1
    attempt = ProductionJobAttempt(
        attempt_id=f"attempt-{uuid.uuid4().hex[:12]}",
        job_id=job.job_id,
        attempt_number=attempt_number,
        status=AttemptStatus.RUNNING,
        started_at=_now(),
        finished_at=None,
        error_code=None,
        error_message=None,
        result=None,
    )
    save_attempt(operational_root, attempt)

    try:
        resolved = resolve_production(
            job.production_id, query=query, compiled_root=compiled_root, music_root=music_root
        )
    except ProductionResolutionError as error:
        result = {
            "placeholder": True,
            "outcome": "superseded",
            "message": f"Production no longer resolves: {error}",
        }
        return _finish(job, attempt, operational_root, outcome=JobStatus.SUPERSEDED, result=result)

    if is_parameterized_action_type(job.action_id):
        # v0.92.0 -- parameterized jobs are never plan-membership
        # gated (see the docstring above); re-validate the job's own
        # stored target against the fresh `query` instead.
        try:
            validate_parameters(
                job.action_id,
                job.parameters or {},
                production_id=job.production_id,
                query=query,
            )
        except ProductionJobError as error:
            result = {
                "placeholder": False,
                "outcome": "superseded",
                "message": (
                    f"'{job.action_id}' parameters are no longer valid for "
                    f"Production '{job.production_id}': {error.message}"
                ),
            }
            return _finish(
                job, attempt, operational_root, outcome=JobStatus.SUPERSEDED, result=result
            )
    else:
        plan = build_plan(resolved)
        blocked = {action.action_id: action for action in plan.blocked_actions}
        available = {action.action_id: action for action in plan.available_actions}

        if job.action_id in blocked:
            result = {
                "placeholder": True,
                "outcome": "blocked",
                "message": blocked[job.action_id].reason,
            }
            return _finish(job, attempt, operational_root, outcome=JobStatus.BLOCKED, result=result)

        if job.action_id not in available:
            result = {
                "placeholder": True,
                "outcome": "superseded",
                "message": (
                    f"'{job.action_id}' is no longer part of Production "
                    f"'{job.production_id}''s current plan."
                ),
            }
            return _finish(job, attempt, operational_root, outcome=JobStatus.SUPERSEDED, result=result)

    running_job = replace(job, status=JobStatus.RUNNING, updated_at=_now())
    write_job(operational_root, running_job)

    # v0.89.0 -- "Governed Production Handlers": a registered handler
    # (currently review_animation/export_reel only -- see
    # production.handlers's own module docstring for the full mapping
    # and why every other action_id stays on the placeholder) takes
    # over from here; every other action_id keeps running the
    # deterministic v0.88.0 placeholder, unchanged. Either path
    # produces the exact same result shape and the exact same
    # FAILED/SUCCEEDED handling below -- a handler is not a different
    # execution mode, just a real implementation of the same call site.
    handler = get_handler(running_job.action_id)

    try:
        if handler is not None:
            handler_context = HandlerContext(
                query=query,
                compiled_root=compiled_root,
                music_root=music_root,
                knowledge_root=knowledge_root,
            )
            handler_result = handler(running_job, handler_context)
            if handler_result.outcome != "succeeded":
                raise ProductionActionHandlerError(handler_result.message)
            result = handler_result.to_dict()
        else:
            result = execute_placeholder(running_job)
    except ProductionActionHandlerError as error:
        finished_at = _now()
        failed_attempt = replace(
            attempt,
            status=AttemptStatus.FAILED,
            finished_at=finished_at,
            error_code=ErrorCode.EXECUTION_ERROR.value,
            error_message=str(error),
        )
        save_attempt(operational_root, failed_attempt)
        failed_job = replace(
            running_job, status=JobStatus.FAILED, updated_at=finished_at, attempt_count=attempt_number
        )
        write_job(operational_root, failed_job)
        _release_claim(operational_root, job.job_id)
        return failed_job
    except Exception as error:  # pragma: no cover -- the placeholder never raises; guarded for schema completeness
        finished_at = _now()
        failed_attempt = replace(
            attempt,
            status=AttemptStatus.FAILED,
            finished_at=finished_at,
            error_code=ErrorCode.EXECUTION_ERROR.value,
            error_message=str(error),
        )
        save_attempt(operational_root, failed_attempt)
        failed_job = replace(
            running_job, status=JobStatus.FAILED, updated_at=finished_at, attempt_count=attempt_number
        )
        write_job(operational_root, failed_job)
        _release_claim(operational_root, job.job_id)
        return failed_job

    return _finish(running_job, attempt, operational_root, outcome=JobStatus.SUCCEEDED, result=result)


def process_one(
    op_root: Path,
    *,
    worker_id: str,
    query_factory: Callable[[], KnowledgeQuery],
    compiled_root: Path,
    music_root: Path | None = None,
    lease_seconds: float = 300.0,
    production_id: str | None = None,
    knowledge_root: Path | None = None,
) -> ProductionJob | None:
    """One full worker step: recover abandoned claims, then claim and
    fully process at most one job. Returns the processed job, or
    `None` if the queue was empty. `query_factory` is called fresh
    immediately before revalidation -- never reused from claim time --
    so revalidation genuinely re-reads the Canon as it stands right
    now, not as it stood when this job was queued or claimed.
    `knowledge_root` (v0.92.0) is threaded straight through to
    `revalidate_and_run()`/`HandlerContext` -- `None` is fine for a
    worker that only ever processes classic (non-parameterized) jobs,
    since only `artwork.generate`/`voice.generate` handlers read it."""

    recover_abandoned_claims(op_root)
    job = claim_next_job(op_root, worker_id=worker_id, lease_seconds=lease_seconds, production_id=production_id)
    if job is None:
        return None

    query = query_factory()
    return revalidate_and_run(
        job,
        query=query,
        compiled_root=compiled_root,
        music_root=music_root,
        operational_root=op_root,
        knowledge_root=knowledge_root,
    )


def run_worker_loop(
    op_root: Path,
    *,
    worker_id: str,
    query_factory: Callable[[], KnowledgeQuery],
    compiled_root: Path,
    music_root: Path | None = None,
    lease_seconds: float = 300.0,
    poll_interval_seconds: float = 2.0,
    max_iterations: int | None = None,
    production_id: str | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    on_result: Callable[[ProductionJob | None], None] | None = None,
    knowledge_root: Path | None = None,
) -> int:
    """The standalone worker process's own main loop: repeatedly call
    `process_one()`, sleeping `poll_interval_seconds` only when the
    queue was empty (never sleep right after doing real work -- drain
    the queue as fast as it'll go). `max_iterations` bounds the loop
    for tests and `--once`-style callers; `None` runs until the
    process is killed, the same as any other long-lived worker.
    `production_id`, if given, scopes every claim attempt to that one
    Production's own queue -- passed straight through to `process_one()`
    / `claim_next_job()`, unset by default so a worker drains every
    Production's queue. Returns how many jobs were actually processed
    (any terminal outcome -- SUCCEEDED/BLOCKED/SUPERSEDED/FAILED all
    count)."""

    processed = 0
    iterations = 0
    while max_iterations is None or iterations < max_iterations:
        iterations += 1
        job = process_one(
            op_root,
            worker_id=worker_id,
            query_factory=query_factory,
            compiled_root=compiled_root,
            music_root=music_root,
            lease_seconds=lease_seconds,
            production_id=production_id,
            knowledge_root=knowledge_root,
        )
        if on_result is not None:
            on_result(job)
        if job is not None:
            processed += 1
            continue
        if max_iterations is not None and iterations >= max_iterations:
            break
        sleep_fn(poll_interval_seconds)
    return processed
