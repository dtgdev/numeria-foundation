"""`numeria_forge.agents.contract` -- Agent Foundation (v7.2.0).

The one interface every specialist Agent implements (PRD §2). An
`Agent` is a domain identity (`id`/`name`/`domain`) plus a declared,
inspectable set of `capabilities` -- the real `production.planner`
action ids this Agent claims domain ownership of -- and four methods
a Producer calls in a fixed order (PRD §23):

    can_handle(action_id)          -- capability discovery, no I/O
    prepare(task, context)          -- validate/normalize, no execution
    execute(task, context)          -- do the work, return AgentResult
    validate(result)                -- did it actually succeed
    summarize(result)               -- one human-readable line

No method here invents new business logic. `execute()` on a
job-backed specialist (`ArtDirectorAgent`/`VoiceDirectorAgent`/
`AnimationDirectorAgent`) delegates to the identical
`production.jobs.create_job()` -> `production.worker.
claim_next_job()`/`revalidate_and_run()` sequence `forge production
execute` already runs -- this contract is a thin, typed shape wrapped
*around* that existing lifecycle, never a replacement for it (PRD
§26, "No agent theater": an Agent that claims a capability it cannot
actually execute must say so honestly through `AgentResult.category
== HUMAN_DECISION_REQUIRED`, never fabricate a result).
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.result import AgentResult
from numeria_forge.agents.task import AgentTask


class Agent(ABC):
    """Base class for every specialist Agent. Subclasses set
    `id`/`name`/`domain` as class-level constants and declare
    `capabilities` as a fixed tuple of `production.planner`
    `action_id` strings (including, where relevant, the dynamic
    `resolve_warning:` prefix -- see `can_handle()`)."""

    #: Short, stable, unique identifier (e.g. `"art-director"`) --
    #: the `AgentRegistry` lookup key.
    id: str = ""
    #: Producer-facing display name (e.g. `"Art Director"`) -- reuses
    #: the exact PRD §16 specialist labels `producerVoice.ts` (v7.1.0)
    #: already established on the frontend, so a future consumer
    #: surface built on top of this backend would show a name a
    #: creator has already seen.
    name: str = ""
    #: Domain this Agent owns (e.g. `"art"`, `"voice"`,
    #: `"animation"`, `"story"`, `"character"`, `"learning"`,
    #: `"publishing"`) -- one Agent per domain, registered once in
    #: `AgentRegistry`.
    domain: str = ""
    #: The real, already-existing `production.planner` action ids
    #: (classic or parameterized) this Agent claims. Never invented --
    #: every entry must correspond to something `planner.
    #: ACTION_CATALOG`, `parameters.registered_parameterized_action_
    #: types()`, or the dynamic `resolve_warning:` family already
    #: produces.
    capabilities: tuple[str, ...] = ()

    def can_handle(self, action_id: str) -> bool:
        """Pure capability check, no I/O -- `True` iff `action_id` is
        one of this Agent's declared `capabilities`, or (for
        `resolve_warning:<code>`, the planner's one unbounded action
        family) `action_id` starts with a capability this Agent
        registered with a trailing colon. Subclasses that don't own
        any warning-family actions never need to override this."""

        if action_id in self.capabilities:
            return True
        return any(
            capability.endswith(":") and action_id.startswith(capability)
            for capability in self.capabilities
        )

    def prepare(self, task: AgentTask, context: ProductionContext) -> AgentTask:
        """Validate/normalize `task` before execution. The default
        implementation is the identity function -- a job-backed
        specialist's real validation already happens inside
        `production.jobs.create_job()`/`production.parameters.
        validate_parameters()` when `execute()` calls them, so most
        subclasses have nothing to add here. A subclass overrides this
        only when it has real, additional domain-level normalization
        to do before that point (none do in this release)."""

        return task

    @abstractmethod
    def execute(self, task: AgentTask, context: ProductionContext) -> AgentResult:
        """Perform the work (or honestly decline to, via
        `AgentResult.category == HUMAN_DECISION_REQUIRED`) and return
        a structured `AgentResult`. Never raises for an ordinary
        domain-level failure -- mirrors `production.handlers.
        HandlerResult`'s own "describe the failure in the result,
        don't throw" convention one layer up."""

    def validate(self, result: AgentResult) -> bool:
        """`True` iff `result` represents a genuinely completed
        action -- the default checks `result.category ==
        ResultCategory.COMPLETED`, the same closed vocabulary
        `worker.revalidate_and_run()`'s own `outcome in
        ("succeeded",)` check already uses one layer down. Subclasses
        rarely need to override this; `PublishingAgent` doesn't
        either, since `from_release()` already reports `COMPLETED`
        only for an actual write."""

        from numeria_forge.agents.result import ResultCategory

        return result.category == ResultCategory.COMPLETED

    def summarize(self, result: AgentResult) -> str:
        """One human-readable line for a developer console / future
        Studio surface -- reuses `result.message` (already
        human-readable, sourced from the real
        `HandlerResult.message`/`ProductionAction.reason`/
        `ReleaseGate.reason` text) prefixed with this Agent's own
        display name, never a re-authored summary that could drift
        from what actually happened."""

        return f"{self.name}: {result.message}"

    def __repr__(self) -> str:  # pragma: no cover -- debug convenience only
        return f"<Agent id={self.id!r} domain={self.domain!r}>"
