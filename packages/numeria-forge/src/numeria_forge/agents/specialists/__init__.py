"""`numeria_forge.agents.specialists` -- Agent Foundation (v7.2.0).

The seven specialist Agents PRD §2 names, one module each. Import
this package and call `register_default_agents()` to populate an
`AgentRegistry` with all seven, in the PRD's own listed order --
never a partial or ad hoc subset."""

from __future__ import annotations

from numeria_forge.agents.registry import AgentRegistry
from numeria_forge.agents.specialists.animation import AnimationDirectorAgent
from numeria_forge.agents.specialists.artwork import ArtDirectorAgent
from numeria_forge.agents.specialists.character import CharacterAgent
from numeria_forge.agents.specialists.learning import LearningAgent
from numeria_forge.agents.specialists.publishing import PublishingAgent
from numeria_forge.agents.specialists.story import StoryAgent
from numeria_forge.agents.specialists.voice import VoiceDirectorAgent

__all__ = [
    "AnimationDirectorAgent",
    "ArtDirectorAgent",
    "CharacterAgent",
    "LearningAgent",
    "PublishingAgent",
    "StoryAgent",
    "VoiceDirectorAgent",
    "register_default_agents",
]


def register_default_agents(registry: AgentRegistry) -> AgentRegistry:
    """Register all seven specialists into `registry`, in the PRD's
    own listed order (Character, Story, Art Director, Voice Director,
    Animation Director, Learning, Publishing). Returns `registry` for
    convenient chaining -- `AgentRegistry()` construction stays the
    caller's own responsibility, so a caller that wants a custom
    subset/order can build one without this helper."""

    for agent_cls in (
        CharacterAgent,
        StoryAgent,
        ArtDirectorAgent,
        VoiceDirectorAgent,
        AnimationDirectorAgent,
        LearningAgent,
        PublishingAgent,
    ):
        registry.register(agent_cls())
    return registry
