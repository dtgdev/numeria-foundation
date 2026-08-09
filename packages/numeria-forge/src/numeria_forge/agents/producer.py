"""`numeria_forge.agents.producer` -- Agent Foundation (v7.2.0).

`Producer` is the thin, user-facing facade the PRD's own persona
language (§1, and the identical `PRODUCER_LABEL = "Your Producer"`
`producerVoice.ts` already established on the frontend in v7.1.0)
asks for, sitting on top of `Orchestrator`. It adds exactly two
things `Orchestrator` deliberately does not:

1. **Plain-language framing** -- one sentence per step, in the same
   register `producerVoice.ts`'s own `composeWelcomeBack()`/
   `composeMilestoneMoment()` use ("Art Director recommends: ...",
   "Waiting on you: ...", "Blocked: ..."), built from real
   `ProductionState`/`AgentResult` fields only -- never an invented
   claim `state.py`'s own docstrings didn't already earn (no "just
   happened" language, no fabricated character names, no session
   history this backend doesn't have).
2. **The run-loop** -- `run_until_blocked()` implements the user's own
   orchestration-loop diagram ("repeat until READY_TO_PUBLISH"),
   stopping honestly at the first of: nothing executable left, a task
   that didn't cleanly complete (needs a human, failed, or is blocked
   -- the loop never plows through a `HUMAN_DECISION_REQUIRED` result
   pretending it succeeded), reaching `READY_TO_PUBLISH` (publishing
   is its own judgment call -- `PublishingAgent.release_book` needs a
   human-supplied `version`, which nothing in this Foundation can
   derive automatically), or a safety step cap.

No method here calls an AI model, invents a next step, or arbitrates
between competing recommendations -- `Orchestrator`/`state.py`
already did all of that deterministically one layer down. This module
only narrates.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.orchestrator import Orchestrator, OrchestratorRunResult
from numeria_forge.agents.registry import AgentRegistry, AgentRegistryError
from numeria_forge.agents.result import AgentResult, ResultCategory
from numeria_forge.agents.state import ProducerState, ProductionState


@dataclass(frozen=True, slots=True)
class ProducerStep:
    """One narrated step -- `OrchestratorRunResult` plus the two
    human-readable sentences a developer diagnostic view (or a future
    consumer UI, per the user's own stated v7.3.0 sequencing) renders
    directly, no further formatting needed."""

    run: OrchestratorRunResult
    next_step_message: str | None
    result_message: str | None

    @property
    def state_after(self) -> ProductionState:
        return self.run.state_after


class Producer:
    """Wraps one `Orchestrator` (and therefore one `AgentRegistry`)
    with the PRD's own persona framing. Stateless across Productions,
    the same way `Orchestrator` itself is -- one `Producer` instance
    is safe to reuse for every Production a caller (CLI, tests, a
    future Studio backend) touches."""

    def __init__(self, registry: AgentRegistry) -> None:
        self._orchestrator = Orchestrator(registry)
        self._registry = registry

    @property
    def orchestrator(self) -> Orchestrator:
        return self._orchestrator

    def status(self, context: ProductionContext) -> ProductionState:
        return self._orchestrator.state(context)

    def frame_next_step(self, state: ProductionState) -> str | None:
        """PRD §16's specialist-credit framing, reused verbatim from
        the frontend's own `producerVoice.ts` pattern: name the owning
        specialist, then state the real `label`/`reason` the planner
        already produced. `None` when `state.next_step` is `None`
        (`TASK_COMPLETE`/nothing left this run)."""

        step = state.next_step
        if step is None:
            return None

        specialist = self._specialist_name(step.owning_domain)
        prefix = "Waiting on you" if not step.executable else specialist
        return f"{prefix}: {step.label}. {step.reason}"

    def frame_result(self, result: AgentResult) -> str:
        """One human-readable line for a just-executed `AgentResult`,
        reusing `Agent.summarize()` when the owning Agent is still
        resolvable (the normal case), falling back to the result's
        own `message` verbatim for the one honest edge case
        (`agent_domain == "unassigned"`, `Orchestrator.execute_task()`'s
        own no-owning-Agent path)."""

        try:
            agent = self._registry.get(result.agent_domain)
        except AgentRegistryError:
            return result.message
        return agent.summarize(result)

    def frame_blocker_state(self, state: ProductionState) -> str | None:
        """A plain sentence for `state.blockers`, when present --
        `None` when there are none. Uses the first blocker only,
        matching `NextStep`'s own "one arbitrated recommendation"
        rule; every blocker is still available on `state.blockers`
        for a caller that wants the full list."""

        if not state.blockers:
            return None
        blocker = state.blockers[0]
        return f"Blocked: {blocker.label}. {blocker.reason}"

    def _specialist_name(self, domain: str | None) -> str:
        if domain is None:
            return "Production Team"
        try:
            return self._registry.get(domain).name
        except AgentRegistryError:
            return "Production Team"

    def execute_next(
        self,
        context: ProductionContext,
        *,
        rebuild_context: Callable[[], ProductionContext] | None = None,
        note: str | None = None,
    ) -> ProducerStep:
        """Run exactly one step (`Orchestrator.run_next()`) and narrate
        it. Safe to call even when nothing is executable -- returns a
        `ProducerStep` with `run.result is None` and
        `next_step_message` describing the guidance-only next step
        instead."""

        run = self._orchestrator.run_next(
            context, rebuild_context=rebuild_context, note=note
        )
        next_step_message = self.frame_next_step(run.state_before)
        result_message = self.frame_result(run.result) if run.result is not None else None
        return ProducerStep(
            run=run, next_step_message=next_step_message, result_message=result_message
        )

    def run_until_blocked(
        self,
        context: ProductionContext,
        *,
        rebuild_context: Callable[[], ProductionContext],
        max_steps: int = 25,
    ) -> list[ProducerStep]:
        """The user's own orchestration-loop diagram: repeat
        `execute_next()` until one of --

        - nothing executable is left (`run.result is None`),
        - the just-executed task's own `AgentResult.category` is
          anything other than `COMPLETED` (a human decision, a block,
          invalid input, or a system error -- the loop stops and hands
          control back rather than retrying or skipping past it),
        - `state_after.overall_status == READY_TO_PUBLISH` (publishing
          is always an explicit, separate call -- see this module's
          own docstring),
        - `max_steps` is reached (a safety cap against a pathological
          planner cycle; every real `production.planner` action this
          Foundation wraps is a finite, terminating stage progression,
          so this should never actually bind in practice).

        `rebuild_context` is required here (unlike `execute_next()`,
        where it's optional) -- a multi-step loop with a stale query
        would silently re-execute against Canon state one or more
        writes out of date, exactly the staleness `production.worker.
        revalidate_and_run()`'s own discipline exists to prevent."""

        steps: list[ProducerStep] = []
        current = context
        for _ in range(max_steps):
            step = self.execute_next(current, rebuild_context=rebuild_context)
            steps.append(step)
            current = step.run.context_after

            if step.run.result is None:
                break
            if step.run.result.category != ResultCategory.COMPLETED:
                break
            if step.run.state_after.overall_status == ProducerState.READY_TO_PUBLISH:
                break
        return steps
