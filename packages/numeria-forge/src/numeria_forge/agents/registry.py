"""`numeria_forge.agents.registry` -- Agent Foundation (v7.2.0).

`AgentRegistry`: register/get/by_capability/list_agents -- the same
four-responsibility shape `production.registry`
(action-id governance) and `generation.registry.
GenerationProviderRegistry` (provider lookup) already each establish
independently in this codebase. A third, independent implementation
of the same pattern here is deliberate, not an oversight: this
registry's keys are Agent domains, not action ids or provider ids, and
importing either existing registry class would conflate three
genuinely different lookup axes (what actions exist at all, which
provider generates a given medium, which Agent owns a given domain)
into one type that would have to know about all three.
"""

from __future__ import annotations

from numeria_forge.agents.contract import Agent


class AgentRegistryError(Exception):
    """Raised for a lookup against an unregistered domain -- mirrors
    `generation.errors.ProviderNotFoundError`'s "one stable exception
    type per registry" convention."""


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, Agent] = {}
        self._registration_order: list[str] = []

    def register(self, agent: Agent) -> None:
        """Register `agent`, keyed by its own `domain`. Re-registering
        the same domain replaces the prior instance in place but keeps
        its original registration-order position -- identical
        semantics to `GenerationProviderRegistry.register()`, for the
        same reason (a reloaded Agent shouldn't silently jump the
        queue any ordered iteration relies on)."""

        if not agent.domain:
            raise AgentRegistryError(
                f"Agent '{agent.id or agent!r}' has no domain set -- every "
                "Agent must declare a non-empty 'domain' class attribute."
            )
        if agent.domain not in self._agents:
            self._registration_order.append(agent.domain)
        self._agents[agent.domain] = agent

    def get(self, domain: str) -> Agent:
        agent = self._agents.get(domain)
        if agent is None:
            raise AgentRegistryError(f"no registered Agent for domain '{domain}'")
        return agent

    def list_agents(self) -> tuple[Agent, ...]:
        """Every registered Agent, in registration order -- what a
        developer diagnostic view (`forge agents list`) renders, and
        the PRD's own "agent capability discovery" (§13) satisfied at
        the registry level: iterate this, read each Agent's own
        `.capabilities`."""

        return tuple(self._agents[domain] for domain in self._registration_order)

    def by_capability(self, action_id: str) -> Agent | None:
        """The first registered Agent (registration order) whose
        `can_handle(action_id)` is `True`, or `None` if no Agent
        claims this action -- mirrors `production.workflow.
        resolveWorkflow()`'s own "first registered resolver that
        supports the entity wins" rule (the frontend Creative Workflow
        Engine, v4.29.0) one layer down in the backend, the same
        "exactly one owner, deterministic by registration order"
        shape this whole Foundation already uses everywhere it needs
        to pick one thing from several candidates."""

        for domain in self._registration_order:
            agent = self._agents[domain]
            if agent.can_handle(action_id):
                return agent
        return None
