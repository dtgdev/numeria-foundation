"""`numeria_forge.agents.specialists.publishing` -- Agent Foundation
(v7.2.0).

`PublishingAgent` owns two genuinely different real actions:

- `mark_production_ready` -- the planner's own classic
  `ACTION_CATALOG` entry. `production.handlers`'s own v0.89.0 module
  docstring is explicit that no handler exists for it and never will
  under this shape: "there is no mutable 'ready' field on the
  Production entity anywhere in the Canon schema." Running it through
  `run_job_task()` therefore always executes `worker.
  execute_placeholder()` -- this Agent reports that honestly
  (`AgentResult.is_placeholder=True`, message rewritten to say so)
  rather than letting a placeholder "succeeded" read as a real
  governed write.
- `release_book` -- not a `planner.ACTION_CATALOG` member at all (no
  `create_job()`/job-queue path exists for it), but a real, governed,
  Canon-writing action: `production.release.release_book()` (v5.0.0),
  which re-evaluates the Story/Artwork/Voice/Canon-valid gates fresh
  and writes a real `release`/`release_history` block onto the
  Production entity. This is this Foundation's one genuinely
  consequential "Publishing" action, and the flagship proof-of-concept
  (`docs/architecture/AGENT_FOUNDATION.md`) exercises it for real
  against Detective Derivative's Production. `task.parameters` must
  supply `version` -- there is no default version this Agent could
  honestly invent."""

from __future__ import annotations

from dataclasses import replace

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.contract import Agent
from numeria_forge.agents.result import AgentResult, ResultCategory, from_release
from numeria_forge.agents.task import AgentTask
from numeria_forge.agents.specialists._execution import run_job_task


class PublishingAgent(Agent):
    id = "publishing"
    name = "Publishing"
    domain = "publishing"
    capabilities = ("mark_production_ready", "release_book")

    def execute(self, task: AgentTask, context: ProductionContext) -> AgentResult:
        if task.action_id == "release_book":
            return self._release(task, context)

        result = run_job_task(self.domain, task, context)
        if result.is_placeholder:
            result = replace(
                result,
                message=(
                    "'mark_production_ready' has no governed write operation in this "
                    "Foundation yet -- no mutable 'ready' field exists on the Production "
                    "entity's own Canon schema (see production.handlers's own v0.89.0 "
                    "note). This ran as a no-op placeholder, not a real state change. "
                    "Use 'release_book' for a real, governed Publishing action."
                ),
            )
        return result

    def _release(self, task: AgentTask, context: ProductionContext) -> AgentResult:
        from numeria_forge.production.release import ReleaseError, release_book

        version = (task.parameters or {}).get("version")
        if not version:
            from numeria_forge.agents.blocker import Blocker

            return AgentResult(
                agent_domain=self.domain,
                action_id=task.action_id,
                outcome="invalid_input",
                category=ResultCategory.INVALID_INPUT,
                message="release_book requires a 'version' parameter -- none was supplied.",
                blocker=Blocker(
                    action_id=task.action_id,
                    label="Release",
                    reason="No version supplied.",
                ),
            )

        try:
            readiness = release_book(
                task.production_id,
                version,
                released_by=context.acting_as,
                query=context.query,
            )
        except ReleaseError as error:
            return from_release(
                self.domain, task.action_id, released=False, readiness=None, message=str(error)
            )

        gate_summary = "; ".join(f"{g.name}: {g.reason}" for g in readiness.gates)
        return from_release(
            self.domain,
            task.action_id,
            released=True,
            readiness=readiness,
            message=f"Released version '{version}'. {gate_summary}",
        )
