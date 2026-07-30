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

#: v1.8.0 -- "Character Appearance Approval & Publishing Workflow".
#: The governed-field floor an Appearance Bible must clear before it
#: can be approved into CANON. Lives here (not in
#: `CharacterAppearanceValidator` or `appearance.workflow`) so both can
#: import it from a single, dependency-free source: the validator's own
#: WARNING-level "missing governed field" check and the workflow's
#: ERROR-level approval gate must never drift out of sync about which
#: fields count as "governed," and neither of those two modules may
#: import from the other without creating a circular import (the
#: validator already depends on this vocabulary module; the workflow
#: needs this exact list too).
REQUIRED_GOVERNED_FIELDS: tuple[str, ...] = (
    "character",
    "hair",
    "eyes",
    "face_shape",
    "build",
    "height",
    "skin_tone",
    "smile",
    "expression_range",
)

#: v1.6.8 -- "Character Diversity Attributes". Two more small, genuinely
#: closed sets living under the optional `diversity_attributes` block
#: (see `appearance.resolver.ResolvedDiversityAttributes`) -- chosen
#: for the same reason `height` earned a closed vocabulary above and
#: `hair`/`skin_tone` did not: hair *texture* and overall body *type*
#: read as a small number of recognizable categories a portrait
#: prompt can act on consistently, where the color/style captured by
#: the existing freeform `hair` field and the prose captured by
#: `build` have far more real variety than a short enum could honestly
#: hold. `disability_traits`/`cultural_signifiers` (the block's other
#: two sub-fields) stay open freeform lists, the same "accessories/
#: forbidden" reasoning -- lived human experience of disability and
#: cultural dress is far too varied, and far too personal, to force
#: into a fixed enum without flattening it into something reductive.
DIVERSITY_ATTRIBUTE_VOCABULARY: dict[str, tuple[str, ...]] = {
    "hair_texture": (
        "straight",
        "wavy",
        "curly",
        "coily",
        "locs",
        "bald",
    ),
    "body_type": (
        "slim",
        "athletic",
        "average",
        "curvy",
        "stocky",
        "plus-size",
    ),
    #: v1.9.0 -- "Character Diversity Attributes" (extension). Facial
    #: structure reads as a small number of recognizable categories a
    #: portrait prompt can act on consistently, the same reasoning
    #: `hair_texture`/`body_type` already established -- unlike
    #: `nose_profile`/`lips`/`jaw_shape`/`cheekbones` below, which stay
    #: open freeform (facial structure beyond overall eye shape is too
    #: varied, and too personal, to force into a short enum without
    #: flattening it into something reductive).
    "eye_shape": (
        "round",
        "almond",
        "monolid",
        "hooded",
        "deep-set",
    ),
    #: v1.9.0. A Character's apparent age bracket -- deliberately the
    #: same five categories `SUPPORTED_HEIGHT_CATEGORIES` already uses
    #: (both read "relative to the rest of the cast," not an absolute
    #: measurement), but tracked as its own field: a Character's
    #: height and apparent age are correlated in the common case, not
    #: identical -- a story may still want to draw them independently.
    "age_range": tuple(sorted(SUPPORTED_HEIGHT_CATEGORIES)),
}

#: v1.9.0 -- "Character Diversity Attributes" (extension). Advisory
#: only: unlike every field in `DIVERSITY_ATTRIBUTE_VOCABULARY` above,
#: this checks the pre-existing, already-required top-level
#: `skin_tone` field (not a `diversity_attributes` sub-field) --
#: `skin_tone` has been a required, freeform governed field since
#: v1.2.0, so this is deliberately a WARNING-level suggestion
#: (`CharacterAppearanceValidator` checks it, `resolve_character_
#: appearance()` never enforces it), not a new requirement. Every
#: `CharacterAppearance` authored before this release keeps validating
#: exactly as it did -- an existing value like "Fair" that predates
#: this vocabulary simply earns an advisory WARNING the next time
#: `forge validate` runs with this opt-in check enabled, never a build
#: failure.
SUPPORTED_SKIN_TONE_CATEGORIES: tuple[str, ...] = (
    "Very Light",
    "Light",
    "Light Medium",
    "Medium",
    "Medium Brown",
    "Dark Brown",
    "Deep Brown",
)

#: v1.9.0 -- new freeform (open, no closed vocabulary) diversity
#: sub-fields, added to `diversity_attributes` alongside the two
#: closed-vocabulary fields above and the two open freeform *list*
#: fields (`disability_traits`/`cultural_signifiers`) already there.
#: Each is a single freeform string, the same "too varied and too
#: personal for a fixed enum" reasoning `accessories`/`forbidden`/
#: `disability_traits`/`cultural_signifiers` already follow -- a
#: signature hairstyle, a nose's profile, or a beard's shape has far
#: more honest real-world variety than any short enum could capture
#: without flattening it into something reductive. Listed here (not
#: enforced anywhere) purely so every reader of this module can see
#: the complete v1.9.0 field set in one place.
DIVERSITY_FREEFORM_FIELDS: tuple[str, ...] = (
    "hair_style",
    "hair_length",
    "nose_profile",
    "lips",
    "jaw_shape",
    "cheekbones",
    "freckles",
    "facial_hair",
)
