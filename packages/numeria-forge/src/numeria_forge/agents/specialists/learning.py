"""`numeria_forge.agents.specialists.learning` -- Agent Foundation
(v7.2.0).

`LearningAgent` mirrors `CharacterAgent`'s own honesty: registered for
domain completeness (PRD §2 names a Learning Agent explicitly), zero
`capabilities` in this release. Learning Model authoring (learning
objectives, educational completeness) lives entirely in the Book
Studio frontend + its own backend write endpoint (v5.4.0) -- a
Book-level authoring surface, not a `production.planner` action id
this package's job/handler machinery could route to. See
`CharacterAgent`'s own module docstring for the identical reasoning,
and `docs/architecture/AGENT_FOUNDATION.md`'s "Declined" section."""

from __future__ import annotations

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.contract import Agent
from numeria_forge.agents.result import AgentResult, ResultCategory
from numeria_forge.agents.task import AgentTask


class LearningAgent(Agent):
    id = "learning"
    name = "Learning Team"
    domain = "learning"
    capabilities = ()

    def execute(self, task: AgentTask, context: ProductionContext) -> AgentResult:  # pragma: no cover
        return AgentResult(
            agent_domain=self.domain,
            action_id=task.action_id,
            outcome="unsupported",
            category=ResultCategory.SYSTEM_ERROR,
            message=(
                "LearningAgent has no real backend production action in this release -- "
                "Learning Model authoring lives in the Book Studio frontend, not "
                "production.planner. This call should be unreachable; see "
                "AGENT_FOUNDATION.md's 'Declined' section."
            ),
        )
