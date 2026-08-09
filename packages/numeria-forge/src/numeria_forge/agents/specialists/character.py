"""`numeria_forge.agents.specialists.character` -- Agent Foundation
(v7.2.0).

`CharacterAgent` is registered for domain completeness and capability
discovery (PRD §2's own initial roster names a Character Agent
explicitly) but declares zero `capabilities` in this release, on
purpose: Character/Relationships/Appearance readiness in this
repository is tracked entirely by the *frontend* TypeScript Character
Production Ladder (`apps/studio/frontend/src/studios/CharacterStudio/
characterProductionLadder.ts`, v6.0.0/v7.0.0) -- the backend Python
`production.planner.ACTION_CATALOG` this whole `numeria_forge.agents`
package is built on has no Character-scoped action id at all; a
`Production` in this backend is rooted at a *Book*, not a Character.
Claiming a fabricated `character.*` action id here just to give this
Agent something to "own" would be exactly the "agent theater" this
Foundation's own governing rule forbids. `execute()` therefore always
returns a `SYSTEM_ERROR`-categorized result naming this honest gap --
it should be unreachable in practice, since `AgentRegistry.
by_capability()` never routes to an Agent whose `can_handle()` never
returns `True`. See `docs/architecture/AGENT_FOUNDATION.md`'s
"Declined" section for the full reasoning and what a future release
bridging the frontend ladder into this backend planner would need."""

from __future__ import annotations

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.contract import Agent
from numeria_forge.agents.result import AgentResult, ResultCategory
from numeria_forge.agents.task import AgentTask


class CharacterAgent(Agent):
    id = "character"
    name = "Character Team"
    domain = "character"
    capabilities = ()

    def execute(self, task: AgentTask, context: ProductionContext) -> AgentResult:  # pragma: no cover
        return AgentResult(
            agent_domain=self.domain,
            action_id=task.action_id,
            outcome="unsupported",
            category=ResultCategory.SYSTEM_ERROR,
            message=(
                "CharacterAgent has no real backend production action in this release -- "
                "Character/Relationships/Appearance readiness is tracked by the frontend "
                "Character Production Ladder, not by production.planner. This call should "
                "be unreachable; see AGENT_FOUNDATION.md's 'Declined' section."
            ),
        )
