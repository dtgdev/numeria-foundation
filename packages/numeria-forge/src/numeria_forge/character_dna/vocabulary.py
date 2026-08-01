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

#: v2.8.0 -- "Character DNA Structured Authoring". Nine more small,
#: named-option sets covering the Studio's own authoring-speed
#: complaint (see docs/architecture/CHARACTER_DNA.md's v2.8.0
#: section): most of Biological & Visual Identity, Clothing Identity,
#: and Personality DNA were freeform text, which made authoring feel
#: like "a long government form." These tuples exist purely so the
#: Character DNA Studio can offer a chip-picker with a "Custom..."
#: escape hatch instead of a blank text box -- they are deliberately
#: NOT wired into `resolve_character_dna()` (which stays exactly as
#: unopinionated about field content as it always was) and, this
#: release, NOT wired into `CharacterDnaValidator` either (unlike
#: `appearance.vocabulary.SUPPORTED_SKIN_TONE_CATEGORIES`) -- adding
#: nine new WARNING-level advisory checks is validator-hardening
#: scope, not authoring-UX scope, and the picker's own "Custom..."
#: option already keeps every one of these fields non-blocking. Every
#: `CharacterDna` authored before this release -- including any value
#: that doesn't appear in any list below -- keeps resolving and
#: validating exactly as it did; the Studio simply shows that existing
#: value as "Custom" with the real text preserved, never silently
#: rewritten or dropped.
BODY_BUILD_OPTIONS: tuple[str, ...] = (
    "Slim",
    "Athletic",
    "Average",
    "Muscular",
    "Stocky",
    "Sturdy",
    "Lanky",
)

#: Deliberately the same seven bands `appearance.vocabulary.
#: SUPPORTED_SKIN_TONE_CATEGORIES` already uses -- one shared scale
#: for "skin tone" across both Bible-shaped entities, rather than two
#: Studios inventing two different vocabularies for the same concept.
SKIN_TONE_OPTIONS: tuple[str, ...] = (
    "Very Light",
    "Light",
    "Light Medium",
    "Medium",
    "Medium Brown",
    "Dark Brown",
    "Deep Brown",
)

EYE_COLOR_OPTIONS: tuple[str, ...] = (
    "Brown",
    "Dark Brown",
    "Hazel",
    "Green",
    "Blue",
    "Gray",
    "Amber",
    "Black",
)

HAIR_COLOR_OPTIONS: tuple[str, ...] = (
    "Black",
    "Dark Brown",
    "Brown",
    "Auburn",
    "Blonde",
    "Red",
    "Gray",
    "White",
    "Silver",
    "Blue",
    "Purple",
)

HAIR_STYLE_OPTIONS: tuple[str, ...] = (
    "Short",
    "Long",
    "Curly",
    "Wavy",
    "Straight",
    "Braided",
    "Locs",
    "Afro",
    "Bald",
    "Ponytail",
    "Bun",
)

#: Picker options for the freeform `clothing.signature_outfit` field
#: -- selecting one of these writes the archetype name itself into
#: `signature_outfit` (no new backend field: `resolve_character_dna()`
#: still reads one plain string, exactly as before). "Custom..." keeps
#: authoring a bespoke outfit description exactly as free as it always
#: was, and every DNA record authored before this release -- including
#: values like "Ethiopian Traditional cloth" -- keeps resolving
#: unmodified, shown by the Studio as a "Custom" outfit.
CLOTHING_ARCHETYPE_OPTIONS: tuple[str, ...] = (
    "Traditional",
    "Explorer",
    "Royal",
    "Scientist",
    "Captain",
    "Detective",
    "Scholar",
    "Guide",
    "Warrior",
    "Inventor",
)

LEADERSHIP_STYLE_OPTIONS: tuple[str, ...] = (
    "Commander",
    "Mentor",
    "Explorer",
    "Detective",
    "Inventor",
    "Guardian",
    "Strategist",
)

SPEECH_STYLE_OPTIONS: tuple[str, ...] = (
    "Calm",
    "Energetic",
    "Wise",
    "Humorous",
    "Formal",
    "Playful",
    "Direct",
    "Poetic",
)

#: An ordered scale (not an unordered set, unlike every other tuple in
#: this module) -- the Studio renders this one as a slider/segmented
#: scale ("None" ... "Chaotic") rather than a plain chip row, per the
#: v2.8.0 feedback's own "None ─────●──────── Playful" mockup. Order
#: matters here: index position is what the slider snaps to.
HUMOR_LEVEL_OPTIONS: tuple[str, ...] = (
    "None",
    "Dry",
    "Playful",
    "Witty",
    "Boisterous",
    "Chaotic",
)
