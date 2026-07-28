"""`numeria_forge.composition` -- the Composition Bible Foundation
(v1.3.0). A `CompositionBible` is Canon's governed scene-framing
authority -- how an illustration is composed (camera distance/angle,
subject placement, reading direction, focus, background/foreground
density, negative space, visual emphasis, page orientation, text-safe
area, horizon position, depth layering), as distinct from `StyleBible`
(shared rendering technique) and `CharacterAppearance` (what one
Character looks like). Read by `resolve_composition_bible()` below and
folded, deterministically, into every governed artwork prompt
(`numeria_forge.artwork.prompt`) by whichever caller opts in. See
docs/architecture/COMPOSITION_BIBLE.md.
"""

from __future__ import annotations

from numeria_forge.composition.resolver import (
    ResolvedCompositionBible,
    CompositionResolutionError,
    default_composition_bible_id,
    default_composition_bible_id_for_target_use,
    resolve_composition_bible,
)

__all__ = [
    "ResolvedCompositionBible",
    "CompositionResolutionError",
    "default_composition_bible_id",
    "default_composition_bible_id_for_target_use",
    "resolve_composition_bible",
]
