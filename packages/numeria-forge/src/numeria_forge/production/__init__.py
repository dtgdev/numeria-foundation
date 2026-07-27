"""`numeria_forge.production` -- Production Foundation (v0.85.0),
Producer Planning Foundation (v0.86.0), and Production Job Foundation
(v0.87.0), and Job Processing (v0.88.0).

A `Production` is the root object a creator actually thinks in terms
of ("I'm making Book 3"), rolling up the already-existing Story
(Book Composition), Artwork, Voice (Narrated Reel), and Animation
(Animation Studio) pipelines into one status board and a deterministic
Timeline (`resolve_production()`). `plan_production()` (v0.86.0) reads
that same status board and calculates the valid next actions --
deterministically, never from an LLM. `create_job()` (v0.87.0)
establishes the execution domain model on top of that plan -- a
`ProductionJob` durably records that an available action was
requested and approved. `worker.process_one()`/`run_worker_loop()`
(v0.88.0) claim and process those jobs -- atomically, with leases and
abandoned-claim recovery -- always re-resolving and re-planning the
Production fresh immediately before a job runs, so a stale or
duplicate action can never execute. Still no real animation/artwork/
voice/publishing handler -- only a normalized placeholder result; that
comes next. See docs/architecture/PRODUCTION_FOUNDATION.md,
docs/architecture/PRODUCER_PLANNING_FOUNDATION.md,
docs/architecture/PRODUCTION_JOB_FOUNDATION.md, and
docs/architecture/PRODUCTION_JOB_PROCESSING.md.
"""

from numeria_forge.production.models import (
    ProductionResolutionError,
    ProductionStage,
    ResolvedProduction,
    STAGE_ORDER,
    StageState,
)
from numeria_forge.production.planner import (
    ACTION_CATALOG,
    ProductionAction,
    ProductionPlan,
    build_plan,
    plan_production,
)
from numeria_forge.production.resolver import resolve_production
from numeria_forge.production.approvals import ProductionJobApproval
from numeria_forge.production.attempts import (
    AttemptStatus,
    ProductionJobAttempt,
    list_attempts,
    save_attempt,
)
from numeria_forge.production.errors import ErrorCode, ProductionJobError
from numeria_forge.production.registry import (
    ActionDefinition,
    get_action,
    is_registered,
    registered_action_ids,
)
from numeria_forge.production.jobs import (
    JobStatus,
    ProductionJob,
    cancel_job,
    create_job,
    get_job,
    list_jobs,
    operational_root,
    write_job,
)
from numeria_forge.production.worker import (
    claim_next_job,
    execute_placeholder,
    process_one,
    recover_abandoned_claims,
    revalidate_and_run,
    run_worker_loop,
)

__all__ = [
    "ACTION_CATALOG",
    "ActionDefinition",
    "AttemptStatus",
    "ErrorCode",
    "JobStatus",
    "ProductionAction",
    "ProductionJob",
    "ProductionJobApproval",
    "ProductionJobAttempt",
    "ProductionJobError",
    "ProductionPlan",
    "ProductionResolutionError",
    "ProductionStage",
    "ResolvedProduction",
    "STAGE_ORDER",
    "StageState",
    "build_plan",
    "cancel_job",
    "claim_next_job",
    "create_job",
    "execute_placeholder",
    "get_action",
    "get_job",
    "is_registered",
    "list_attempts",
    "list_jobs",
    "operational_root",
    "plan_production",
    "process_one",
    "recover_abandoned_claims",
    "registered_action_ids",
    "resolve_production",
    "revalidate_and_run",
    "run_worker_loop",
    "save_attempt",
    "write_job",
]
