"""`numeria_forge.production` -- Production Foundation (v0.85.0),
Producer Planning Foundation (v0.86.0), Production Job Foundation
(v0.87.0), Job Processing (v0.88.0), and Governed Production Handlers
(v0.89.0).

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
duplicate action can never execute. `production.handlers` (v0.89.0)
wires the first real handlers in behind that same execution step --
`review_animation` and `export_reel` now call the exact same
`resolve_animation()`/`export_reel_mp4()` pipelines the CLI/Studio
already use; every other action_id still runs the v0.88.0 placeholder.
See docs/architecture/PRODUCTION_FOUNDATION.md,
docs/architecture/PRODUCER_PLANNING_FOUNDATION.md,
docs/architecture/PRODUCTION_JOB_FOUNDATION.md,
docs/architecture/PRODUCTION_JOB_PROCESSING.md, and
docs/architecture/GOVERNED_PRODUCTION_HANDLERS.md.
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
from numeria_forge.production.handlers import (
    ActionHandler,
    ArtworkGenerationContext,
    HandlerContext,
    HandlerResult,
    ProductionActionHandlerError,
    VoiceGenerationContext,
    get_handler,
    register_handler,
    registered_handler_action_ids,
)
from numeria_forge.production.parameters import (
    EligibleTarget,
    ParameterizedActionDefinition,
    ProductionActionParameter,
    get_parameterized_action,
    is_parameterized_action_type,
    list_eligible_targets,
    register_parameterized_action,
    registered_parameterized_action_types,
    validate_parameters,
)
from numeria_forge.production.scene_pipeline import (
    DEPARTMENTS,
    BookDepartmentProgress,
    DepartmentSummary,
    SceneProductionStatus,
    resolve_book_department_progress,
    resolve_scene_production,
)
from numeria_forge.production.release import (
    ReleaseError,
    ReleaseGate,
    ReleaseReadiness,
    evaluate_release_readiness,
    release_book,
)

__all__ = [
    "ACTION_CATALOG",
    "ActionDefinition",
    "ActionHandler",
    "ArtworkGenerationContext",
    "AttemptStatus",
    "BookDepartmentProgress",
    "DEPARTMENTS",
    "DepartmentSummary",
    "EligibleTarget",
    "ErrorCode",
    "HandlerContext",
    "HandlerResult",
    "JobStatus",
    "ParameterizedActionDefinition",
    "ProductionAction",
    "ProductionActionHandlerError",
    "ProductionActionParameter",
    "ProductionJob",
    "ProductionJobApproval",
    "ProductionJobAttempt",
    "ProductionJobError",
    "ProductionPlan",
    "ProductionResolutionError",
    "ProductionStage",
    "ReleaseError",
    "ReleaseGate",
    "ReleaseReadiness",
    "ResolvedProduction",
    "STAGE_ORDER",
    "SceneProductionStatus",
    "StageState",
    "VoiceGenerationContext",
    "build_plan",
    "cancel_job",
    "claim_next_job",
    "create_job",
    "evaluate_release_readiness",
    "execute_placeholder",
    "get_action",
    "get_handler",
    "get_job",
    "get_parameterized_action",
    "is_parameterized_action_type",
    "is_registered",
    "list_attempts",
    "list_eligible_targets",
    "list_jobs",
    "operational_root",
    "plan_production",
    "process_one",
    "recover_abandoned_claims",
    "register_handler",
    "register_parameterized_action",
    "registered_action_ids",
    "registered_handler_action_ids",
    "registered_parameterized_action_types",
    "release_book",
    "resolve_book_department_progress",
    "resolve_production",
    "resolve_scene_production",
    "revalidate_and_run",
    "run_worker_loop",
    "save_attempt",
    "validate_parameters",
    "write_job",
]
