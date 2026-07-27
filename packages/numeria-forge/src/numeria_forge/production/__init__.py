"""`numeria_forge.production` -- Production Foundation (v0.85.0).

A `Production` is the root object a creator actually thinks in terms
of ("I'm making Book 3"), rolling up the already-existing Story
(Book Composition), Artwork, Voice (Narrated Reel), and Animation
(Animation Studio) pipelines into one status board and a deterministic
Timeline. See docs/architecture/PRODUCTION_FOUNDATION.md.
"""

from numeria_forge.production.models import (
    ProductionResolutionError,
    ProductionStage,
    ResolvedProduction,
    STAGE_ORDER,
    StageState,
)
from numeria_forge.production.resolver import resolve_production

__all__ = [
    "ProductionResolutionError",
    "ProductionStage",
    "ResolvedProduction",
    "STAGE_ORDER",
    "StageState",
    "resolve_production",
]
