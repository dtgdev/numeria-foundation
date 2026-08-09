"""Agent Foundation (v7.2.0).

Numeria's Production Foundation (v0.85.0-v5.0.0) already resolves a
Production's true state (Scenes -> Story -> Artwork -> Voice ->
Animation), plans its one next action, and executes real governed
work through a job/handler/worker lifecycle and a direct governed
release write. This package gives that already-real system the
formal shape a PRD explicitly asked for: "One Producer owns the
journey. Specialist agents own domain expertise. All agents share the
same production context and obey the same Canon truth."

    Creator
        |
        v
    Producer (producer.py)              -- persona + narration + run-loop
        |
        v
    Orchestrator (orchestrator.py)      -- deterministic engine:
        |                                  resolve -> state -> dispatch
        v
    AgentRegistry (registry.py)         -- domain -> Agent lookup
        |
        v
    Agent (contract.py)                 -- 7 specialists (specialists/)
        |
        v
    production.jobs / production.worker / production.release
        (unchanged -- this package wraps, never replaces, that
        existing job/handler/worker lifecycle and the direct
        release_book() governed write)
        |
        v
    Canon

Every specialist Agent (`specialists/`) is a thin, honestly-scoped
wrapper: `ArtDirectorAgent`/`VoiceDirectorAgent`/
`AnimationDirectorAgent` execute real work through the existing
`production.jobs`/`production.worker` lifecycle; `PublishingAgent`
wraps the existing `production.release.release_book()` governed
write; `StoryAgent` honestly reports its one real capability as
human-only (no handler exists for it); `CharacterAgent`/
`LearningAgent` are registered with zero capabilities, since no
backend `production.planner` action exists for either domain yet --
an honest, documented gap, not a fabricated one (see
`docs/architecture/AGENT_FOUNDATION.md`'s "Declined" section for the
full reasoning, and each specialist module's own docstring for its
individual scope).

This package deliberately does NOT: expose multiple assistants to a
creator (the persona surface stays singular -- "Your Producer", per
v7.1.0's `producerVoice.ts` and this package's own `producer.py`),
call an LLM anywhere in its own decision path (every next-step
selection is `production.planner.plan_production()`'s existing
deterministic output, read-only), replace any existing deterministic
workflow engine (frontend `characterProductionLadder.ts`/Creative
Workflow Engine, v4.29.0-v7.1.0, is untouched and remains a genuinely
separate, Character-scoped system -- see `context.py`'s own docstring
for why this Foundation doesn't bridge that gap this release), or
build the "Google-simple" consumer home page the PRD itself deferred
to a hypothetical v7.3.0.
"""

from __future__ import annotations

from numeria_forge.agents.blocker import Blocker, blockers_from_plan
from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.contract import Agent
from numeria_forge.agents.orchestrator import Orchestrator, OrchestratorRunResult
from numeria_forge.agents.producer import Producer, ProducerStep
from numeria_forge.agents.registry import AgentRegistry, AgentRegistryError
from numeria_forge.agents.result import (
    AgentResult,
    ResultCategory,
    categorize_job,
    from_job,
    from_release,
    human_decision_required,
)
from numeria_forge.agents.specialists import (
    AnimationDirectorAgent,
    ArtDirectorAgent,
    CharacterAgent,
    LearningAgent,
    PublishingAgent,
    StoryAgent,
    VoiceDirectorAgent,
    register_default_agents,
)
from numeria_forge.agents.state import (
    NextStep,
    ProducerState,
    ProductionState,
    ProductionStep,
    build_production_state,
    compute_producer_state,
)
from numeria_forge.agents.task import AgentTask

__all__ = [
    "Agent",
    "AgentRegistry",
    "AgentRegistryError",
    "AgentResult",
    "AgentTask",
    "AnimationDirectorAgent",
    "ArtDirectorAgent",
    "Blocker",
    "CharacterAgent",
    "LearningAgent",
    "NextStep",
    "Orchestrator",
    "OrchestratorRunResult",
    "Producer",
    "ProducerState",
    "ProducerStep",
    "ProductionContext",
    "ProductionState",
    "ProductionStep",
    "PublishingAgent",
    "ResultCategory",
    "StoryAgent",
    "VoiceDirectorAgent",
    "blockers_from_plan",
    "build_production_state",
    "categorize_job",
    "compute_producer_state",
    "from_job",
    "from_release",
    "human_decision_required",
    "register_default_agents",
]
