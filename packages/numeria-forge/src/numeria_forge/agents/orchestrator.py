"""`numeria_forge.agents.orchestrator` -- Agent Foundation (v7.2.0).

The deterministic engine layer the user's own architecture message
named explicitly, sitting between `Producer` (the user-facing framing
in `producer.py`) and `AgentRegistry`. `Orchestrator` owns exactly
three responsibilities, none of them new logic:

1. **Resolve** -- call `production.resolver.resolve_production()` once
   per Canon read, then `production.planner.build_plan()` on that same
   result (never `plan_production()`'s own convenience wrapper, which
   would resolve twice for the one call site here that needs both the
   `ProductionPlan` and the underlying `ResolvedProduction` -- `state.
   build_production_state()` requires both).
2. **State** -- reshape that `(plan, resolved)` pair into the one
   canonical `ProductionState` via `agents.state.build_production_state()`,
   wiring `owning_domain_of` to `AgentRegistry.by_capability(action_id)
   .domain` -- the one place this module touches `AgentRegistry`.
3. **Execute one task** -- given an `AgentTask`, find its owning Agent
   via `AgentRegistry.by_capability()`, call `Agent.prepare()` then
   `Agent.execute()`, and return the `AgentResult` -- never more than
   one task per call, per the PRD's own "Producer arbitration resolves
   to one action" rule (§14) already enforced one layer down by
   `state._next_step_from_plan()`'s "first available, else first
   recommended" selection.

`run_next()` is where the PRD's mandatory "refresh production state
after every task" rule (§16 of the user's own orchestration loop
diagram) actually lives: it always recomputes `ProductionState` after
executing a task, using a **freshly rebuilt** `ProductionContext` if
the caller supplies one via `rebuild_context` -- the same discipline
`production.worker.revalidate_and_run()` already enforces one layer
down ("a query is a point-in-time snapshot; never reused across a
write"). This module has no way to rebuild a `KnowledgeQuery` itself
(that requires `CanonicalKnowledgeModel.build_from_root()`, which
lives in `numeria_forge.knowledge`, outside this package's dependency
surface on purpose -- see `context.py`'s own docstring on why
`ProductionContext` stays a thin superset of `HandlerContext` rather
than owning Canon loading itself). A caller that doesn't pass
`rebuild_context` gets a state recomputed against the *same* Canon
snapshot the task just ran against -- honest for a read-only task
(`resolve_warning:`-style human-decision responses), stale for a
write, which is exactly why `producer.py`'s CLI-facing callers always
supply one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.registry import AgentRegistry
from numeria_forge.agents.result import AgentResult, ResultCategory
from numeria_forge.agents.state import ProductionState, build_production_state
from numeria_forge.agents.task import AgentTask
from numeria_forge.production.models import ResolvedProduction
from numeria_forge.production.planner import ProductionPlan, build_plan
from numeria_forge.production.resolver import resolve_production


@dataclass(frozen=True, slots=True)
class OrchestratorRunResult:
    """What `run_next()` hands back: the state *before* the task ran
    (so a caller can show "here's what we were about to do"), the
    `AgentResult` of the one task executed (`None` if there was
    nothing executable to run), and the freshly recomputed state
    *after* -- the PRD's own mandatory-refresh rule, always applied,
    never optional."""

    state_before: ProductionState
    result: AgentResult | None
    state_after: ProductionState
    context_after: ProductionContext


@dataclass(frozen=True, slots=True)
class Orchestrator:
    """Deterministic engine over one `AgentRegistry`. Holds no
    Production-specific state itself -- every method takes a fresh
    `ProductionContext` explicitly, so one `Orchestrator` instance is
    safely reused across many Productions/runs (mirrors
    `GenerationProviderRegistry`'s own "the registry is stateless
    infrastructure, state lives in the caller's objects" shape)."""

    registry: AgentRegistry

    def _owning_domain_of(self, action_id: str) -> str | None:
        agent = self.registry.by_capability(action_id)
        return agent.domain if agent else None

    def resolve(
        self, context: ProductionContext
    ) -> tuple[ProductionPlan, ResolvedProduction]:
        """One Canon read (`resolve_production()`), reused for both
        the `ProductionPlan` and the raw `ResolvedProduction` --
        `build_production_state()` needs both, and re-resolving twice
        for one logical Producer step would violate this package's
        own "one query, one point-in-time snapshot" rule."""

        resolved = resolve_production(
            context.production_id,
            query=context.query,
            compiled_root=context.compiled_root,
            music_root=context.music_root,
        )
        plan = build_plan(resolved)
        return plan, resolved

    def state(self, context: ProductionContext) -> ProductionState:
        """The canonical `ProductionState` for `context.production_id`
        right now, against `context.query`'s own Canon snapshot."""

        plan, resolved = self.resolve(context)
        return build_production_state(
            context.production_id,
            plan,
            resolved,
            owning_domain_of=self._owning_domain_of,
        )

    def execute_task(self, task: AgentTask, context: ProductionContext) -> AgentResult:
        """Dispatch one `AgentTask` to its owning Agent
        (`AgentRegistry.by_capability(task.action_id)`) and return the
        resulting `AgentResult`. If no registered Agent claims
        `task.action_id`, this is a Foundation gap (an action the
        planner produced that no Agent has been given ownership of
        yet -- e.g. `resolve_warning:` codes today), reported
        honestly as `SYSTEM_ERROR` rather than raising, matching
        every other `Agent.execute()` implementation's own "describe
        the failure in the result" convention."""

        agent = self.registry.by_capability(task.action_id)
        if agent is None:
            return AgentResult(
                agent_domain="unassigned",
                action_id=task.action_id,
                outcome="no_agent",
                category=ResultCategory.SYSTEM_ERROR,
                message=(
                    f"No registered Agent claims capability '{task.action_id}'. "
                    "This is a Foundation gap, not a Production problem -- see "
                    "docs/architecture/AGENT_FOUNDATION.md for which action ids "
                    "have no owning Agent yet."
                ),
            )
        prepared = agent.prepare(task, context)
        return agent.execute(prepared, context)

    def run_next(
        self,
        context: ProductionContext,
        *,
        rebuild_context: Callable[[], ProductionContext] | None = None,
        note: str | None = None,
    ) -> OrchestratorRunResult:
        """Resolve the single arbitrated next step, execute it if
        executable, and always return a freshly recomputed state
        afterward (PRD's mandatory-refresh rule). If `state.next_step`
        is `None` or not `executable` (guidance-only -- a human
        decision, not automatable work), no task is executed and
        `result` is `None`; the state is still returned so a caller
        can render the guidance."""

        state_before = self.state(context)
        if state_before.next_step is None or not state_before.next_step.executable:
            return OrchestratorRunResult(
                state_before=state_before,
                result=None,
                state_after=state_before,
                context_after=context,
            )

        task = AgentTask(
            production_id=context.production_id,
            action_id=state_before.next_step.action_id,
            note=note
            or f"Producer: next available action -- {state_before.next_step.reason}",
        )
        result = self.execute_task(task, context)

        context_after = rebuild_context() if rebuild_context is not None else context
        state_after = self.state(context_after)
        return OrchestratorRunResult(
            state_before=state_before,
            result=result,
            state_after=state_after,
            context_after=context_after,
        )
