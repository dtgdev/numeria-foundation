"""Closed vocabularies for `StyleBible`'s four enum-shaped governed
fields (`line_style`/`lighting`/`rendering`/`camera`). Single source
of truth, imported by both `StyleBibleValidator` (which warns on an
unrecognized value) and anything that wants to offer a picker of valid
choices (the Artwork Style Studio's own "edit governed fields" UI) --
never duplicated between the two, the same "one table, many readers"
convention `numeria_forge.domain.canon.prefixes` already established
for entity types.

Deliberately NOT enforced by `resolve_style_bible()` itself (see that
module's own docstring): resolution only normalizes structure, it
never rejects a value on vocabulary grounds -- that's a semantic
governance question for `StyleBibleValidator` to raise as a WARNING,
not a hard failure that would make a StyleBible impossible to resolve
at all while someone is still authoring it.
"""

from __future__ import annotations

#: How heavy/expressive linework reads across every illustration.
SUPPORTED_LINE_STYLES: frozenset[str] = frozenset(
    {"thin", "medium", "thick", "varied", "none"}
)

#: The overall lighting mood every illustration should share.
SUPPORTED_LIGHTING: frozenset[str] = frozenset(
    {"bright", "soft", "dramatic", "moody", "natural"}
)

#: The rendering technique every illustration should share.
SUPPORTED_RENDERING: frozenset[str] = frozenset(
    {"painterly", "flat", "cel-shaded", "watercolor", "digital", "sketch"}
)

#: How the "camera" (composition/framing) reads across every
#: illustration.
SUPPORTED_CAMERA: frozenset[str] = frozenset(
    {"cinematic", "flat", "dynamic", "eye-level", "wide"}
)

#: Every governed field that must be a valid `#RRGGBB` hex color.
HEX_COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"
