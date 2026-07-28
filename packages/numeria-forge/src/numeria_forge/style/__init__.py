"""`numeria_forge.style` -- the Artwork Style Bible Foundation
(v1.1.0). A `StyleBible` is Canon's one governed visual authority --
the visual-language counterpart to a Character Bible -- read by
`resolve_style_bible()` below and folded, deterministically, into
every governed artwork prompt (`numeria_forge.artwork.prompt`) by
whichever caller opts in. See
docs/architecture/ARTWORK_STYLE_BIBLE.md.
"""

from __future__ import annotations

from numeria_forge.style.resolver import (
    ResolvedStyle,
    StyleBibleResolutionError,
    default_style_bible_id,
    resolve_style_bible,
)

__all__ = [
    "ResolvedStyle",
    "StyleBibleResolutionError",
    "default_style_bible_id",
    "resolve_style_bible",
]
