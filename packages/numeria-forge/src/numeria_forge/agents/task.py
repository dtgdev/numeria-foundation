"""`numeria_forge.agents.task` -- Agent Foundation (v7.2.0).

`AgentTask` is the PRD's own envelope (§8) for "the Producer asked an
Agent to do something" -- built by the Producer, handed to
`Agent.prepare()`/`Agent.execute()`. It is deliberately a thin,
job-shaped wrapper: everything it carries (`production_id`,
`action_id`, `parameters`) is exactly what `production.jobs.
create_job()` already requires positionally/by-keyword, so
`Producer.execute_next()` can build a `ProductionJob` straight from an
`AgentTask` without any translation layer that could silently drop or
rename a field.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True, slots=True)
class AgentTask:
    """One unit of work the Producer is asking a specific Agent to
    perform, against one Production. `parameters` is `None` for a
    classic (unparameterized) action id -- the same
    `production.jobs.create_job(parameters=...)` convention, not a
    new one."""

    production_id: str
    action_id: str
    parameters: dict[str, str] | None = None
    #: A human-readable note carried straight through to
    #: `production.jobs.create_job(note=...)` / the eventual
    #: `ProductionJobApproval.note` -- e.g. "Producer: next available
    #: action after Story stage completed."
    note: str | None = None
    #: Idempotency key threaded straight through to
    #: `create_job(idempotency_key=...)` -- `None` by default (the
    #: Producer's own single-run-per-call semantics don't need one;
    #: a caller driving repeated automatic runs against the same
    #: Production should supply a stable key per logical task).
    idempotency_key: str | None = None
    requested_at: str = field(default_factory=_utc_now_iso)

    def to_dict(self) -> dict:
        return {
            "production_id": self.production_id,
            "action_id": self.action_id,
            "parameters": self.parameters,
            "note": self.note,
            "idempotency_key": self.idempotency_key,
            "requested_at": self.requested_at,
        }
