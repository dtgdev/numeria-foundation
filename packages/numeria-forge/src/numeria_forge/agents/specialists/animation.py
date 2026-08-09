"""`numeria_forge.agents.specialists.animation` -- Agent Foundation
(v7.2.0).

`AnimationDirectorAgent` owns the `animation` domain across all four
of the planner's own animation-stage actions: `attach_animation_
direction`/`resolve_animation_errors` (recommended-only -- no
handler exists; choosing a camera plan or which specific animation
fix to apply is real creative/authoring judgment, per `production.
handlers`'s own v0.89.0 docstring on exactly these two ids) and
`review_animation`/`export_reel` (real, job-backed -- the first two
handlers this whole Foundation ever got, v0.89.0, calling the exact
`resolve_animation()`/`export_reel_mp4()` pipelines `forge animation
preview`/`forge animation export` already use).

The dynamic `resolve_warning:<code>` action family (one id per
outstanding WARNING diagnostic, e.g. `resolve_warning:animation.
missing-music`) is deliberately *not* claimed by this or any Agent in
this release -- `production.handlers` has never registered a handler
for that prefix (see its own module docstring), so no specialist can
honestly claim to execute it. It still surfaces correctly as
guidance-only advisory through `NextStep.advisories`/`ProductionPlan.
recommended_actions` -- see `docs/architecture/AGENT_FOUNDATION.md`'s
"Declined" section for why this is an honest gap, not an oversight."""

from __future__ import annotations

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.contract import Agent
from numeria_forge.agents.result import AgentResult, human_decision_required
from numeria_forge.agents.task import AgentTask
from numeria_forge.agents.specialists._execution import run_job_task

_HUMAN_ONLY = ("attach_animation_direction", "resolve_animation_errors")


class AnimationDirectorAgent(Agent):
    id = "animation-director"
    name = "Animation Director"
    domain = "animation"
    capabilities = ("attach_animation_direction", "resolve_animation_errors", "review_animation", "export_reel")

    def execute(self, task: AgentTask, context: ProductionContext) -> AgentResult:
        if task.action_id in _HUMAN_ONLY:
            from numeria_forge.production.planner import plan_production

            plan = plan_production(
                task.production_id,
                query=context.query,
                compiled_root=context.compiled_root,
                music_root=context.music_root,
            )
            reason = next(
                (a.reason for a in plan.recommended_actions if a.action_id == task.action_id),
                "This Production's animation stage needs a decision only a human can make.",
            )
            return human_decision_required(self.domain, task.action_id, reason)

        return run_job_task(self.domain, task, context)
