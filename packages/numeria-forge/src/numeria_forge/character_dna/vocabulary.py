"""Closed vocabularies for `CharacterDna`'s enum-shaped governed
fields (v2.7.0 -- "Character DNA Studio"). Single source of truth,
imported by both `CharacterDnaValidator` (warns on an unrecognized
value) and the Character DNA Studio's own pickers -- the same "one
table, many readers" convention `numeria_forge.appearance.vocabulary`
already established.

Species/gender/ethnicity/age_category are the four PRD-specified
closed sets under Biological Identity; everything else in Biological/
Clothing/Personality stays open freeform, the same "real-world
variety a short enum can't honestly capture" reasoning
`numeria_forge.appearance.vocabulary` already applies to `hair`/
`eyes`/`build`/`skin_tone`.
"""

from __future__ import annotations

SPECIES_OPTIONS: tuple[str, ...] = (
    "Human",
    "Spirit",
    "Mathematical Being",
    "Creature",
    "Machine",
    "Custom",
)

GENDER_OPTIONS: tuple[str, ...] = (
    "Male",
    "Female",
    "Non-binary",
    "Unknown",
)

ETHNICITY_OPTIONS: tuple[str, ...] = (
    "African",
    "East Asian",
    "European",
    "South Asian",
    "Middle Eastern",
    "Latino",
    "Mixed",
    "Custom",
)

AGE_CATEGORY_OPTIONS: tuple[str, ...] = (
    "Child",
    "Teenager",
    "Young Adult",
    "Adult",
    "Middle Age",
    "Senior",
)

#: The governed-field floor a `CharacterDna` must clear before it can
#: be approved into CANON -- mirrors `appearance.vocabulary.
#: REQUIRED_GOVERNED_FIELDS`'s own reasoning: both `CharacterDnaValidator`
#: (WARNING-level) and `character_dna.workflow` (ERROR-level approval
#: gate) import this single list so neither can drift out of sync
#: about what counts as "governed." Deliberately a small floor --
#: `character` (the pointer) plus the five fields that make a DNA
#: record structurally usable at all (`canonical_name`, `role`,
#: `mathematical_domain`, `mathematical_symbol`, `core_mission`) and
#: the four Biological Identity fields Task 2 locks
#: (`species`/`gender`/`ethnicity`/`age_category`). Everything else --
#: alias/hero_title/galaxy/constellation/archetype, the rest of
#: Biological Identity, all of Clothing Identity, all of Personality
#: DNA -- stays optional enrichment, authored progressively and
#: tracked by `character_dna.readiness` rather than blocking
#: resolution outright (Task 4's whole "DNA completeness" dashboard
#: only makes sense if a DNA record can exist, resolve, and still be
#: partially authored).
REQUIRED_GOVERNED_FIELDS: tuple[str, ...] = (
    "character",
    "canonical_name",
    "role",
    "mathematical_domain",
    "mathematical_symbol",
    "core_mission",
    "species",
    "gender",
    "ethnicity",
    "age_category",
)
