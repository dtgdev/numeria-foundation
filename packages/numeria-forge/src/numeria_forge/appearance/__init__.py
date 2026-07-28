"""`numeria_forge.appearance` -- the Character Appearance Bible
(v1.2.0). A `CharacterAppearance` is Canon's per-Character governed
visual identity -- hair, eyes, face shape, build, height, skin tone,
smile, expression range, signature accessories, and forbidden traits
-- read by `resolve_character_appearance()` below and folded,
deterministically, into a Character's portrait prompt
(`numeria_forge.artwork.prompt.build_portrait_prompt()`) by whichever
caller opts in. Distinct from `numeria_forge.style` (which governs
the shared illustration *technique* every character is drawn with,
not what any one character actually looks like). See
docs/architecture/CHARACTER_APPEARANCE_BIBLE.md.
"""

from __future__ import annotations

from numeria_forge.appearance.resolver import (
    ResolvedAppearance,
    AppearanceResolutionError,
    find_appearance_for_character,
    resolve_character_appearance,
)

__all__ = [
    "ResolvedAppearance",
    "AppearanceResolutionError",
    "find_appearance_for_character",
    "resolve_character_appearance",
]
