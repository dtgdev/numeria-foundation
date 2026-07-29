"""`numeria_forge.reference` -- the Character Reference Set Foundation
(v1.5.0). Where `numeria_forge.appearance` governs *what a Character
looks like* in words, `numeria_forge.reference` governs *which
already-published images* are the authoritative visual references for
that Character -- the missing bridge between Canon and
reference-guided image generation. A `CharacterReferenceSet` points
only at already-published `ArtworkTake` records (never an arbitrary
uploaded image), keeping the Canon self-contained: every visual
reference this Foundation ever hands to a provider was itself
generated, reviewed, and published through this Foundation's own
pipeline.

Deliberately additive, never a prompt-text ingredient:
`numeria_forge.artwork.prompt` carries a resolved reference set's id/
version/references through onto `ArtworkPrompt` structurally, but
never folds any of it into `.text` -- the prompt builder remains the
one place a governed specification becomes text, and reference images
are never that. A provider that doesn't support reference-guided
generation (every provider shipped before this release) simply never
reads the new fields and behaves byte-for-byte as before.

See docs/architecture/CHARACTER_REFERENCE_SET.md.
"""

from __future__ import annotations

from numeria_forge.reference.resolver import (
    REFERENCE_RESOLVER_VERSION,
    ReferenceResolutionError,
    ResolvedCharacterReferenceSet,
    ResolvedReferenceAsset,
    find_active_reference_set_for_character,
    resolve_character_reference_set,
)
from numeria_forge.reference.vocabulary import (
    REFERENCE_ROLES,
    REQUIRED_REFERENCE_ROLES,
)

__all__ = [
    "REFERENCE_RESOLVER_VERSION",
    "REFERENCE_ROLES",
    "REQUIRED_REFERENCE_ROLES",
    "ReferenceResolutionError",
    "ResolvedCharacterReferenceSet",
    "ResolvedReferenceAsset",
    "find_active_reference_set_for_character",
    "resolve_character_reference_set",
]
