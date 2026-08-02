"""Constellation Framework (v3.2.0 -- "Task 3: Constellation
Framework"). "Separate galaxies from constellations. Galaxies become
mathematical worlds. Constellations become mathematical ideas."

`Constellation` is a brand-new, Galaxy-scoped Canon entity type --
each one belongs to exactly one `Galaxy` (via its own `galaxy` field,
the same slug-pointer convention `Character.galaxy` already
established in v3.1.0), and represents one named grouping of
mathematical ideas within that galaxy (e.g. Calculus Galaxy's "Great
Calculus", "Optimization", "Differential Equations" constellations).

This is deliberately a *third* distinct meaning of the word
"constellation" in this codebase, alongside two pre-existing ones:

    1. The Cosmos's per-hero relationship web ("reveal a hero's
       constellation of bonds") -- `UniverseConstellationEdge`,
       `constellationMode`, the "Constellation Map" toolbar toggle in
       `FocusCosmosShell.tsx`. Entirely untouched by this release --
       lives in different frontend modules, different CSS classes,
       different data (`Relationship` entities between Characters,
       never `Constellation` entities).
    2. `CharacterDna.identity.constellation` (v2.7.0) -- a freeform,
       optional, per-Character text field, locked once a Character
       has approved artwork or published stories. Also untouched --
       this module introduces no change to `CharacterDna`'s schema,
       and does not read or write that field.

See docs/architecture/CONSTELLATION_FRAMEWORK.md for the full
disambiguation and the acceptance-criteria-by-criteria account of
what "existing constellation rendering migrates cleanly" means given
these three concepts.

Two modules, mirroring `numeria_forge.galaxy`'s own split exactly:

    `resolver` -- read-only. `resolve_constellation()` (published-only,
    structural resolution), `list_constellation_summaries()` (every
    Constellation regardless of status, optionally filtered to one
    galaxy -- the Studio's own authoring list and the live source of
    truth for "which constellations does this galaxy have," never a
    stored list on the Galaxy record itself).

    `workflow` -- the governed lifecycle transitions: `validate_for_
    approval()`, `approve_constellation()`, `publish_constellation()`,
    `create_revision()`. Mirrors `numeria_forge.galaxy.workflow`'s own
    three-status (DRAFT -> APPROVED -> PUBLISHED) shape field-for-
    field, since a Constellation is governed the same way its parent
    Galaxy is.
"""

from numeria_forge.constellation.resolver import (
    ConstellationResolutionError,
    ConstellationSummary,
    ResolvedConstellation,
    list_constellation_summaries,
    resolve_constellation,
)
from numeria_forge.constellation.workflow import (
    ConstellationWorkflowError,
    approve_constellation,
    create_revision,
    publish_constellation,
    validate_for_approval,
)

__all__ = [
    "ConstellationResolutionError",
    "ConstellationSummary",
    "ConstellationWorkflowError",
    "ResolvedConstellation",
    "approve_constellation",
    "create_revision",
    "list_constellation_summaries",
    "publish_constellation",
    "resolve_constellation",
]
