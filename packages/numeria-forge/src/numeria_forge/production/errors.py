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
