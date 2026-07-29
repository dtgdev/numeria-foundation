"""`numeria_forge.scene_plan` -- the Scene Planning Foundation (v1.6.0).
The production-orchestration layer above a `Book`: an ordered, governed
sequence of `ScenePlan` records that turns "a pile of separately
produced assets" into a plannable Story Timeline.

Where the pre-existing `Scene` type (`NUM-SCN`) carries a scene's rich
*narrative* content (summary, emotional beat, dialogue objective,
visual action, narrative beat, atmosphere -- authored across v0.46.0
"Story Experience Expansion" and v0.63.0 "Story Cinematics"), a
`ScenePlan` carries a scene's *production* orchestration: which Book
it belongs to, its position in that Book's timeline (`sequence`), why
it exists in the production (`purpose`), which pipelines still need to
run for it (`required_outputs`), and how it connects to what comes
next (`transition`). A ScenePlan may optionally point at an existing
Scene (`scene: {id: ...}`) to reuse its narrative content rather than
duplicating it -- see `resolve_scene_plan()`'s own fallback rule.

See docs/architecture/SCENE_PLANNING.md.
"""

from __future__ import annotations

from numeria_forge.scene_plan.resolver import (
    REQUIRED_OUTPUT_KINDS,
    SCENE_PLAN_RESOLVER_VERSION,
    TRANSITION_KINDS,
    ResolvedScenePlan,
    ScenePlanResolutionError,
    resolve_scene_plan,
    resolve_story_timeline,
)

__all__ = [
    "REQUIRED_OUTPUT_KINDS",
    "SCENE_PLAN_RESOLVER_VERSION",
    "TRANSITION_KINDS",
    "ResolvedScenePlan",
    "ScenePlanResolutionError",
    "resolve_scene_plan",
    "resolve_story_timeline",
]
