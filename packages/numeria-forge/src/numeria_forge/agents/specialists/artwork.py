"""`numeria_forge.agents.specialists.artwork` -- Agent Foundation
(v7.2.0).

`ArtDirectorAgent` owns the `art` domain: `resolve_artwork`
(recommended-only -- attaching/running the artwork workflow is Studio
authoring work, no handler exists, mirrors `StoryAgent`) and
`artwork.generate` (a real, parameterized, job-backed action --
`production.handlers._artwork_generate_handler()` already calls the
exact governed `artwork.pipeline.generate_take()` `forge artwork
generate` uses, routed through the Generation Provider Registry, per
`production.handlers`'s own v0.92.0/v0.96.0 sections). `execute()`
picks the *first* eligible target (`production.parameters.
list_eligible_targets()`) when `task.parameters` doesn't already name
one -- convenient for an automated Producer run in developer/test
mode; a real caller (a future Studio surface) would always supply an
explicit `artwork_id` instead."""

from __future__ import annotations

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.contract import Agent
from numeria_forge.agents.result import AgentResult, human_decision_required
from numeria_forge.agents.task import AgentTask
from numeria_forge.agents.specialists._execution import run_job_task


class ArtDirectorAgent(Agent):
    id = "art-director"
    name = "Art Director"
    domain = "art"
    capabilities = ("resolve_artwork", "artwork.generate")

    def execute(self, task: AgentTask, context: ProductionContext) -> AgentResult:
        if task.action_id == "resolve_artwork":
            from numeria_forge.production.planner import plan_production

            plan = plan_production(
                task.production_id,
                query=context.query,
                compiled_root=context.compiled_root,
                music_root=context.music_root,
            )
            reason = next(
                (a.reason for a in plan.recommended_actions if a.action_id == task.action_id),
                "The artwork workflow has not been run or attached for this Production.",
            )
            return human_decision_required(self.domain, task.action_id, reason)

        prepared = self._with_target(task, context)
        result = run_job_task(self.domain, prepared, context)
        return self._flag_pending_review(result, prepared, context)

    def _with_target(self, task: AgentTask, context: ProductionContext) -> AgentTask:
        if task.parameters and task.parameters.get("artwork_id"):
            return task
        from dataclasses import replace

        from numeria_forge.production.parameters import list_eligible_targets

        targets = list_eligible_targets("artwork.generate", task.production_id, context.query)
        if not targets:
            return task
        return replace(task, parameters={"artwork_id": targets[0].id})

    def _flag_pending_review(
        self, result: AgentResult, task: AgentTask, context: ProductionContext
    ) -> AgentResult:
        """After a successful `artwork.generate`, check whether more
        than one un-approved draft `ArtworkTake` now exists for this
        target -- if so, this genuinely is "which take should become
        canon," the real comparison `ArtworkTakeComparison`/the Take
        Gallery already render in Studio (v1.14.2/v1.28.0), so this
        result honestly asks for a human decision instead of silently
        reporting `COMPLETED` as if the work were fully done."""

        from dataclasses import replace

        from numeria_forge.agents.result import ResultCategory

        if result.category != ResultCategory.COMPLETED:
            return result
        artwork_id = (task.parameters or {}).get("artwork_id")
        if not artwork_id:
            return result

        takes = context.query.related(artwork_id, "HAS_ARTWORK_TAKE", direction="outgoing")
        pending = [t for t in takes if not t.get("published")]
        if len(pending) <= 1:
            return result

        options = tuple(str(t.id) for t in pending)
        return replace(
            result,
            requires_human_decision=True,
            decision_prompt=(
                f"'{artwork_id}' now has {len(pending)} un-approved draft takes -- "
                "which should become canon?"
            ),
            decision_options=options,
        )
