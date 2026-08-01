"""Galaxy Canon System (v3.1.0 -- "Task 2: Galaxy Canon System").

Promotes the mathematical galaxies of the Cosmos (Calculus, Algebra,
Geometry, Trigonometry, ...) from a purely presentational, frontend-
only lookup table (`apps/studio/frontend/.../universeProfile.ts`)
into governed `Galaxy` Canon entities under `knowledge/galaxies/`,
with the same Draft -> Approve -> Publish (-> Revision) lifecycle
every other Bible-pattern type in this codebase already follows
(`numeria_forge.composition`, `numeria_forge.appearance`, ...).

Two modules:

    `resolver` -- read-only. `resolve_galaxy()` (published-only,
    structural resolution for downstream consumers, mirroring
    `resolve_composition_bible()`'s own contract), `list_galaxy_
    summaries()` (every Galaxy regardless of status, for the Studio's
    authoring list), and `compute_exploration_state()` (the PRD's own
    Active/Emerging/Unexplored classification, computed from real
    `Character.galaxy` field values -- see docs/architecture/
    GALAXY_CANON_SYSTEM.md for why this required a small, additive
    Character schema extension).

    `workflow` -- the governed lifecycle transitions themselves:
    `validate_for_approval()`, `approve_galaxy()`, `publish_galaxy()`,
    `create_revision()`. Mirrors `numeria_forge.appearance.workflow`'s
    own shape closely, adapted to Galaxy's three-status (DRAFT ->
    APPROVED -> PUBLISHED) lifecycle rather than Appearance's two-
    status (DRAFT -> CANON) one -- see that module's own docstring
    for why three statuses, not two, here.
"""

from numeria_forge.galaxy.resolver import (
    ExplorationState,
    GalaxyResolutionError,
    GalaxySummary,
    ResolvedGalaxy,
    compute_exploration_state,
    list_galaxy_summaries,
    resolve_galaxy,
)
from numeria_forge.galaxy.workflow import (
    GalaxyWorkflowError,
    approve_galaxy,
    create_revision,
    publish_galaxy,
    validate_for_approval,
)

__all__ = [
    "ExplorationState",
    "GalaxyResolutionError",
    "GalaxySummary",
    "GalaxyWorkflowError",
    "ResolvedGalaxy",
    "approve_galaxy",
    "compute_exploration_state",
    "create_revision",
    "list_galaxy_summaries",
    "publish_galaxy",
    "resolve_galaxy",
]
