"""`numeria_forge.agents.result` -- Agent Foundation (v7.2.0).

`AgentResult` is the PRD's own return envelope (§8) for "what
happened when an Agent ran a task." Two real execution paths in this
Foundation produce one today:

- The job/worker path (`production.jobs.create_job()` ->
  `production.worker.claim_next_job()`/`revalidate_and_run()`) --
  used by `ArtDirectorAgent`/`VoiceDirectorAgent`/
  `AnimationDirectorAgent` for every action that already has a real
  `production.handlers` handler (`review_animation`, `export_reel`,
  `artwork.generate`, `voice.generate`). `from_job()` builds a result
  from the finished `ProductionJob` this path produces.
- The direct-governed-write path (`production.release.
  release_book()`) -- used by `PublishingAgent`, which is not itself
  a job/handler action at all (see `production.release`'s own module
  docstring: a Release is a governed Canon write, evaluated and
  applied synchronously, never queued). `from_release()` builds a
  result from that call's own `ReleaseReadiness`/`ReleaseError`
  outcome.

Neither path is replaced or re-implemented here.

## Reconciling with the richer "AgentResult" sketch

A proposed architecture for this release additionally asked for
`warnings[]`, `blockers[]`, `requiresHumanDecision`, and a
`humanDecision`/`options[]` question-with-choices shape (the worked
example: "Which voice sounds more like Vector? Voice A / Voice B").
All four are real, grounded additions here -- not fabricated:

- `warnings` reuses whatever non-blocking diagnostics the underlying
  handler/pipeline already produced (e.g. `review_animation`'s own
  WARNING-severity readiness diagnostics) -- never a new diagnostic
  vocabulary.
- `blocker` reuses the exact same `agents.blocker.Blocker` type
  `state.py` already builds from `ProductionPlan.blocked_actions` --
  one Blocker shape for both "the whole Production is blocked" and
  "this one task couldn't run," not two parallel ones, populated here
  from `categorize_job()`'s own `BLOCKED` case.
- `requires_human_decision`/`decision_prompt`/`decision_options` are
  real for exactly the one case this Foundation already supports a
  human comparing options: after `artwork.generate`/`voice.generate`
  creates a new draft take, if more than one un-approved draft take
  now exists for the same target, that *is* "Vector's Take A vs
  Take B, which should become canon?" -- the same comparison
  `ArtworkTakeComparison`/the Take Gallery already render in Studio
  (v1.14.2/v1.28.0). `ArtDirectorAgent`/`VoiceDirectorAgent` populate
  this from `production.parameters._target_status()`-equivalent take
  listing, never a fabricated question.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

from numeria_forge.production.jobs import JobStatus, ProductionJob

if TYPE_CHECKING:
    from numeria_forge.agents.blocker import Blocker
    from numeria_forge.production.release import ReleaseReadiness


class ResultCategory(str, Enum):
    """PRD §24's own failure-categorization vocabulary, mapped
    deterministically from the real, already-narrow outcome
    vocabularies `production.jobs.JobStatus` and `production.errors.
    ErrorCode` already use -- never a new opinion about *why* a
    failure happened beyond what those two already distinguish. See
    `categorize_job()`'s own docstring for the exact mapping and its
    honest limits (most centrally: `production.handlers.
    ProductionActionHandlerError` flattens every underlying pipeline
    exception into one message with no sub-code, so a `FAILED` job's
    category defaults to `SYSTEM_ERROR` rather than a guess at
    `RETRYABLE` this Foundation has no data to justify)."""

    COMPLETED = "completed"
    RETRYABLE = "retryable"
    BLOCKED = "blocked"
    INVALID_INPUT = "invalid_input"
    HUMAN_DECISION_REQUIRED = "human_decision_required"
    SYSTEM_ERROR = "system_error"


@dataclass(frozen=True, slots=True)
class AgentResult:
    """What an `Agent.execute()` call hands back to the orchestrator.
    `outcome` mirrors the underlying system's own vocabulary verbatim
    (a `JobStatus` value, or `"released"`/`"not_ready"` for the
    release path) rather than flattening it -- `category` is the
    PRD's own coarser cross-cutting read on top, never a replacement
    for the real outcome string."""

    agent_domain: str
    action_id: str
    outcome: str
    category: ResultCategory
    message: str
    changed_entity_ids: tuple[str, ...] = ()
    created_entity_ids: tuple[str, ...] = ()
    artifact_paths: tuple[str, ...] = ()
    #: Non-blocking diagnostics carried through from the underlying
    #: handler/pipeline run (e.g. WARNING-severity readiness
    #: findings) -- never invented here.
    warnings: tuple[str, ...] = ()
    #: Set iff `category == ResultCategory.BLOCKED` -- the same
    #: `Blocker` shape `state.py` builds at the whole-Production
    #: level, reused here at the single-task level.
    blocker: "Blocker | None" = None
    #: `True` iff this task's own outcome genuinely requires a human
    #: to choose between options before Canon truth can move forward
    #: (e.g. two new un-approved draft takes now exist). `False` is
    #: the default and covers every classic pipeline-executes-cleanly
    #: case.
    requires_human_decision: bool = False
    decision_prompt: str | None = None
    decision_options: tuple[str, ...] = ()
    #: `True` iff the underlying execution was
    #: `worker.execute_placeholder()` rather than a real registered
    #: `production.handlers` handler -- surfaced honestly rather than
    #: reported as indistinguishable from real work, per this
    #: Foundation's own "no agent theater" governing rule (PRD §26).
    is_placeholder: bool = False
    job_id: str | None = None

    def to_dict(self) -> dict:
        return {
            "agent_domain": self.agent_domain,
            "action_id": self.action_id,
            "outcome": self.outcome,
            "category": self.category.value,
            "message": self.message,
            "changed_entity_ids": list(self.changed_entity_ids),
            "created_entity_ids": list(self.created_entity_ids),
            "artifact_paths": list(self.artifact_paths),
            "warnings": list(self.warnings),
            "blocker": self.blocker.to_dict() if self.blocker else None,
            "requires_human_decision": self.requires_human_decision,
            "decision_prompt": self.decision_prompt,
            "decision_options": list(self.decision_options),
            "is_placeholder": self.is_placeholder,
            "job_id": self.job_id,
        }


def categorize_job(job: ProductionJob) -> ResultCategory:
    """`JobStatus` -> `ResultCategory`, the one deterministic mapping
    every job-backed Agent uses. `SUCCEEDED` -> `COMPLETED`;
    `BLOCKED`/`SUPERSEDED` -> `BLOCKED` (both mean "the current,
    freshly re-checked plan says this can't run right now" -- see
    `worker.revalidate_and_run()`'s own three-outcome docstring);
    `FAILED` -> `SYSTEM_ERROR` (see `ResultCategory.RETRYABLE`'s own
    docstring for why this release doesn't attempt a finer split);
    every other `JobStatus` is unreachable from a job this function is
    ever called on and maps to `SYSTEM_ERROR` defensively rather than
    raising."""

    if job.status == JobStatus.SUCCEEDED:
        return ResultCategory.COMPLETED
    if job.status in (JobStatus.BLOCKED, JobStatus.SUPERSEDED):
        return ResultCategory.BLOCKED
    if job.status == JobStatus.FAILED:
        return ResultCategory.SYSTEM_ERROR
    return ResultCategory.SYSTEM_ERROR


def _blocker_for_job(job: ProductionJob, result_payload: dict) -> "Blocker | None":
    from numeria_forge.agents.blocker import Blocker

    if job.status not in (JobStatus.BLOCKED, JobStatus.SUPERSEDED):
        return None
    return Blocker(
        action_id=job.action_id,
        label=job.action_label,
        reason=str(result_payload.get("message") or job.reason),
    )


def from_job(
    agent_domain: str, job: ProductionJob, *, result_payload: dict | None
) -> AgentResult:
    """Build an `AgentResult` from a `ProductionJob` that has already
    been through `worker.revalidate_and_run()` (i.e. `job.status` is
    terminal). `result_payload` is that same call's own attempt
    result dict (`HandlerResult.to_dict()` shape, or the
    `{"placeholder": True, "outcome": ..., "message": ...}` shape the
    blocked/superseded/placeholder branches produce)."""

    payload = result_payload or {}
    message = str(payload.get("message") or job.reason or job.status.value)
    return AgentResult(
        agent_domain=agent_domain,
        action_id=job.action_id,
        outcome=job.status.value,
        category=categorize_job(job),
        message=message,
        changed_entity_ids=tuple(payload.get("changed_entity_ids") or ()),
        created_entity_ids=tuple(payload.get("created_entity_ids") or ()),
        artifact_paths=tuple(payload.get("artifact_paths") or ()),
        blocker=_blocker_for_job(job, payload),
        is_placeholder=bool(payload.get("placeholder", False)),
        job_id=job.job_id,
    )


def human_decision_required(agent_domain: str, action_id: str, reason: str) -> AgentResult:
    """The result an Agent returns for a `recommended_actions` entry
    it owns the domain framing for but cannot execute -- e.g.
    `StoryAgent` asked to `resolve_story`. Never a job is created for
    this path at all; `reason` is the planner's own real
    `ProductionAction.reason` string, carried through verbatim."""

    return AgentResult(
        agent_domain=agent_domain,
        action_id=action_id,
        outcome="human_decision_required",
        category=ResultCategory.HUMAN_DECISION_REQUIRED,
        message=reason,
        requires_human_decision=True,
        decision_prompt=reason,
    )


def from_release(
    agent_domain: str,
    action_id: str,
    *,
    released: bool,
    readiness: "ReleaseReadiness | None",
    message: str,
) -> AgentResult:
    """Build an `AgentResult` from `production.release.
    release_book()`'s own outcome -- `released=True` on a successful
    write (`category=COMPLETED`), `released=False` when the gates
    weren't all passed (`category=BLOCKED`, `message` names the
    failing gate(s))."""

    from numeria_forge.agents.blocker import Blocker

    changed = ("release",) if released else ()
    blocker = None
    if not released and readiness is not None:
        failing = ", ".join(g.name for g in readiness.gates if g.required and not g.passed)
        blocker = Blocker(action_id=action_id, label="Release", reason=message or failing)
    return AgentResult(
        agent_domain=agent_domain,
        action_id=action_id,
        outcome="released" if released else "not_ready",
        category=ResultCategory.COMPLETED if released else ResultCategory.BLOCKED,
        message=message,
        changed_entity_ids=changed,
        blocker=blocker,
    )
