"""`numeria_forge.production.errors` -- Production Job Foundation
(v0.87.0).

One flat, stable set of error codes for the job-creation/lifecycle
validation this release performs. CLI and backend both catch
`ProductionJobError` and translate `.code` into their own surface
(CLI: a `[bold red]Error[/]` line; backend: an HTTP status plus a
JSON `detail.code`) -- the same "stable strings, not free-form
messages" convention `numeria_forge.diagnostics.Diagnostic.code`
already established one layer down, so a future caller (a worker, an
AI Producer) can branch on `.code` without parsing English text.
"""

from __future__ import annotations

from enum import Enum


class ErrorCode(str, Enum):
    PRODUCTION_NOT_FOUND = "production.job.production-not-found"
    ACTION_NOT_REGISTERED = "production.job.action-not-registered"
    ACTION_NOT_AVAILABLE = "production.job.action-not-available"
    ACTION_BLOCKED = "production.job.action-blocked"
    DUPLICATE_REQUEST = "production.job.duplicate-request"
    JOB_NOT_FOUND = "production.job.not-found"
    JOB_ALREADY_TERMINAL = "production.job.already-terminal"
    #: v0.88.0 -- "Job Processing": the placeholder execution itself
    #: is designed to never raise, but `worker.revalidate_and_run()`
    #: still guards the call and records this code if it ever does --
    #: the attempt schema must be able to represent a real failure
    #: even though this release's own placeholder never produces one.
    EXECUTION_ERROR = "production.job.execution-error"
    #: v0.92.0 -- "Parameterized Production Actions". `action_id`
    #: resolves to a real registered *stage* action (or isn't
    #: registered at all -- see the codes above), but parameters were
    #: supplied for it anyway; only a `ParameterizedActionDefinition`
    #: (`production.parameters`) accepts parameters at all.
    ACTION_NOT_PARAMETERIZED = "production.job.action-not-parameterized"
    #: A required parameter (per the action's own
    #: `ParameterizedActionDefinition.parameters`) is missing from the
    #: request.
    PARAMETER_MISSING = "production.job.parameter-missing"
    #: The request supplied a parameter name the action's own
    #: definition doesn't declare at all -- rejected rather than
    #: silently ignored, so a typo'd parameter name never gets
    #: silently dropped.
    PARAMETER_UNKNOWN = "production.job.parameter-unknown"
    #: A parameter value doesn't resolve to any Canon entity, or
    #: resolves to the wrong entity type for that parameter.
    PARAMETER_ENTITY_NOT_FOUND = "production.job.parameter-entity-not-found"
    #: A parameter value resolves to a real entity of the right type,
    #: but that entity isn't eligible for this action against this
    #: Production right now -- e.g. an `Artwork` whose `Character`
    #: never appears in this Production's own Book.
    PARAMETER_ENTITY_INELIGIBLE = "production.job.parameter-entity-ineligible"
    #: The exact same `idempotency_key` was already used for this
    #: `(production_id, action_id)` pair, but with a *different*
    #: parameter set. Approval is bound to the action *and* its
    #: parameters together (per the spec's own "changing artworkId
    #: invalidates approval" requirement) -- silently treating this as
    #: the same request and returning the old job would let a changed
    #: target slip through under an approval that never covered it.
    IDEMPOTENCY_KEY_PARAMETER_MISMATCH = "production.job.idempotency-key-parameter-mismatch"


class ProductionJobError(Exception):
    """Raised for every job-lifecycle validation failure this release
    can produce. Always carries a stable `code` alongside the
    human-readable `message` -- mirrors `ProductionResolutionError`'s
    own single-flat-exception-type convention one layer down, but with
    a machine-readable code attached, since this module's callers
    (CLI, backend, eventually a worker) need to branch on *why* a
    request failed, not just print the message."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)
