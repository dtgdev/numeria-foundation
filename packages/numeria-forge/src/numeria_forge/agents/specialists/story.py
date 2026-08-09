"""`numeria_forge.agents.specialists.story` -- Agent Foundation
(v7.2.0).

`StoryAgent` owns the `story`/`scenes` domain -- `planner.
ACTION_CATALOG`'s `resolve_story` action, plus the `scenes` stage's
own real gap (no dedicated action id exists for it in the planner
today; `plan_production()`'s own `STAGE_ORDER` treats an un-started
Scene Plan as folded into the "story" remediation path). No handler
exists for `resolve_story` -- writing a Scene's manuscript is real
creative authoring work (`production.jobs`'s own "why only
available_actions, not recommended_actions, is job-eligible"
reasoning), the same category `AI_ASSISTED_AUTHORING.md`'s Story
Co-Pilot family already assists with in the Studio, never
auto-generates. `StoryAgent.execute()` therefore always returns
`human_decision_required()` for its one real capability -- an honest
reflection of this Foundation's actual state, not a limitation of
this release's own implementation."""

from __future__ import annotations

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.contract import Agent
from numeria_forge.agents.result import AgentResult, human_decision_required
from numeria_forge.agents.task import AgentTask


class StoryAgent(Agent):
    id = "story"
    name = "Story Team"
    domain = "story"
    capabilities = ("resolve_story",)

    def execute(self, task: AgentTask, context: ProductionContext) -> AgentResult:
        from numeria_forge.production.planner import plan_production

        plan = plan_production(
            task.production_id,
            query=context.query,
            compiled_root=context.compiled_root,
            music_root=context.music_root,
        )
        reason = next(
            (a.reason for a in plan.recommended_actions if a.action_id == task.action_id),
            "Story requirements are not yet resolved for this Production.",
        )
        return human_decision_required(self.domain, task.action_id, reason)
