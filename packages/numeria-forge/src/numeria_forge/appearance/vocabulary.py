"""Closed vocabularies for `CharacterAppearance`'s enum-shaped
governed fields. Single source of truth, imported by both
`CharacterAppearanceValidator` (which warns on an unrecognized value)
and anything that wants to offer a picker of valid choices (the
Character Appearance Studio's own "edit governed fields" UI) -- never
duplicated between the two, the same "one table, many readers"
convention `numeria_forge.style.vocabulary` already established for
StyleBible.

Deliberately NOT enforced by `resolve_character_appearance()` itself
(see that module's own docstring): resolution only normalizes
structure, it never rejects a value on vocabulary grounds -- that's a
semantic governance question for `CharacterAppearanceValidator` to
raise as a WARNING, not a hard failure that would make an Appearance
Bible impossible to resolve at all while someone is still authoring
it.

Only `height` gets a closed vocabulary in v1.2.0 -- unlike StyleBible's
four enum fields, `hair`/`eyes`/`face_shape`/`build`/`skin_tone`/
`smile` are open freeform description fields (a character's actual
hair color/eye color/build has far more real-world variety than a
five-value enum could honestly capture); `height` is the one field
here that genuinely is a small closed set (relative to a story's cast,
not an absolute measurement) worth validating against.
"""

from __future__ import annotations

#: How a Character's height reads relative to the rest of the cast --
#: a small closed set, not an absolute measurement.
SUPPORTED_HEIGHT_CATEGORIES: frozenset[str] = frozenset(
    {"child", "teen", "young-adult", "adult", "elder"}
)
