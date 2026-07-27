"""`numeria_forge.production` -- Production Foundation (v0.85.0) and
Producer Planning Foundation (v0.86.0).

A `Production` is the root object a creator actually thinks in terms
of ("I'm making Book 3"), rolling up the already-existing Story
(Book Composition), Artwork, Voice (Narrated Reel), and Animation
(Animation Studio) pipelines into one status board and a deterministic
Timeline (`resolve_production()`). `plan_production()` (v0.86.0) reads
that same status board and calculates the valid next actions --
deterministically, from declared stage order and readiness, never from
an LLM. See docs/architecture/PRODUCTION_FOUNDATION.md and
docs/architecture/PRODUCER_PLANNING_FOUNDATION.md.
"""

from numeria_forge.production.models import (
    ProductionResolutionError,
    ProductionStage,
    ResolvedProduction,
    STAGE_ORDER,
    StageState,
)
from numeria_forge.production.planner import (
    ProductionAction,
    ProductionPlan,
    build_plan,
    plan_production,
)
from numeria_forge.production.resolver import resolve_production

__all__ = [
    "ProductionAction",
    "ProductionPlan",
    "ProductionResolutionError",
    "ProductionStage",
    "ResolvedProduction",
    "STAGE_ORDER",
    "StageState",
    "build_plan",
    "plan_production",
    "resolve_production",
]
