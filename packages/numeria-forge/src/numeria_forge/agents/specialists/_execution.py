"""`numeria_forge.agents.specialists._execution` -- Agent Foundation
(v7.2.0).

Shared job-execution helper every job-backed specialist
(`ArtDirectorAgent`/`VoiceDirectorAgent`/`AnimationDirectorAgent`)
calls from its own `execute()` -- one call site for the exact
claim -> revalidate -> run lifecycle `forge production execute`
already runs, so no specialist re-implements it slightly differently.
Not part of `agents.contract`/`agents.result` (which stay free of any
dependency on the job/worker machinery, since `PublishingAgent` never
uses this path at all -- see `production.release`'s own module
docstring)."""

from __future__ import annotations

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.result import AgentResult, from_job
from numeria_forge.agents.task import AgentTask
from numeria_forge.production.attempts import list_attempts
from numeria_forge.production.errors import ProductionJobError
from numeria_forge.production.jobs import create_job
from numeria_forge.production.worker import claim_next_job, revalidate_and_run


def run_job_task(agent_domain: str, task: AgentTask, context: ProductionContext) -> AgentResult:
    """Create the job, claim it, revalidate + run it -- the identical
    sequence `production.worker.process_one()` runs, just driven
    synchronously for one specific task instead of draining a shared
    queue. Returns a structured `AgentResult`; never raises for an
    ordinary domain-level failure (`ProductionJobError` -- an invalid
    parameter, an unregistered action, a blocked/unavailable action --
    is caught and reported through the same `AgentResult` shape a
    successful run would use, per `Agent.execute()`'s own "never
    raises" contract)."""

    op_root = context.operational_root
    try:
        job = create_job(
            task.production_id,
            task.action_id,
            query=context.query,
            compiled_root=context.compiled_root,
            music_root=context.music_root,
            operational_root=op_root,
            approved_by=context.acting_as,
            idempotency_key=task.idempotency_key,
            note=task.note,
            parameters=task.parameters,
        )
    except ProductionJobError as error:
        from numeria_forge.agents.blocker import Blocker
        from numeria_forge.agents.result import ResultCategory

        return AgentResult(
            agent_domain=agent_domain,
            action_id=task.action_id,
            outcome="rejected",
            category=ResultCategory.INVALID_INPUT,
            message=str(error),
            blocker=Blocker(action_id=task.action_id, label=task.action_id, reason=str(error)),
        )

    claimed = claim_next_job(
        op_root, worker_id=f"agent:{agent_domain}", production_id=task.production_id
    )
    # `claimed` may be a different (older) queued job for this
    # Production than the one just created, if others are already
    # queued -- `claim_next_job()`'s own oldest-first FIFO order. Fall
    # back to the job this call just created if the claim raced past
    # it (practically unreachable in this Foundation's single-caller
    # developer/test-mode usage, but handled honestly rather than
    # assumed away).
    target = claimed if claimed is not None and claimed.job_id == job.job_id else job

    finished = revalidate_and_run(
        target,
        query=context.query,
        compiled_root=context.compiled_root,
        music_root=context.music_root,
        operational_root=op_root,
        knowledge_root=context.knowledge_root,
    )

    attempts = list_attempts(op_root, finished.job_id)
    last_result = attempts[-1].result if attempts else None
    return from_job(agent_domain, finished, result_payload=last_result)
