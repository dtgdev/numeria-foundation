"""Character DNA Dashboard readiness (v2.7.0 -- "Character DNA
Studio", Task 4). `compute_dna_readiness()` reads a `CharacterDna`
entity's raw `.data` dict directly -- deliberately not
`ResolvedCharacterDna` (`resolve_character_dna()` refuses to resolve
anything but a fully-governed CANON record; a DRAFT still being
authored, exactly the state this dashboard exists to describe, is the
common case here, so this module works section-by-section against
whatever fields are actually present, the same "usable mid-authoring"
design every resolver's own required-field gate already keeps
separate from validator-level completeness advice).

Four content sections (Identity/Appearance/Clothing/Personality) each
get a 0-100 percentage; Voice Defaults gets a short status string
(the PRD's own dashboard example shows "Missing Accent" rather than a
percentage for that one line); `generation_ready` is the average of
the four percentage sections. `missing` collects one human-readable
message per empty field, in the PRD's own literal phrasing where it
gave one ("Missing age category.", "Skin tone undefined.", "No
signature outfit.", "Height not specified.", "Hair color missing."),
a generic fallback otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass, field

_IDENTITY_FIELDS: tuple[str, ...] = (
    "canonical_name",
    "alias",
    "hero_title",
    "role",
    "mathematical_domain",
    "galaxy",
    "constellation",
    "mathematical_symbol",
    "core_mission",
    "archetype",
)

_BIOLOGY_FIELDS: tuple[str, ...] = (
    "species",
    "gender",
    "ethnicity",
    "age_category",
    "approximate_age",
    "distinctive_features",
)

_APPEARANCE_FIELDS: tuple[str, ...] = (
    "height",
    "body_build",
    "skin_tone",
    "hair_color",
    "hair_style",
    "eye_color",
    "facial_hair",
)

_CLOTHING_FIELDS: tuple[str, ...] = (
    "signature_outfit",
    "primary_colors",
    "secondary_colors",
    "footwear",
    "accessories",
    "symbols",
    "jewelry",
    "cape",
    "hat",
    "weapons",
    "mathematical_artifact",
)

_PERSONALITY_FIELDS: tuple[str, ...] = (
    "core_personality",
    "strengths",
    "weaknesses",
    "leadership_style",
    "speech_style",
    "humor",
    "emotional_tone",
    "motivation",
    "fear",
    "greatest_goal",
)

_VOICE_DEFAULT_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("biology", "gender", "Missing gender."),
    ("biology", "approximate_age", "Missing approximate age."),
    ("personality", "speech_style", "Missing speech style."),
    ("personality", "emotional_tone", "Missing energy/emotional tone."),
)

#: Field-specific missing-field phrasing, literally from the PRD's own
#: Task 4 example where it gave one. Every other field falls back to
#: `"{label} missing."`.
_MISSING_MESSAGES: dict[str, str] = {
    "age_category": "Missing age category.",
    "skin_tone": "Skin tone undefined.",
    "signature_outfit": "No signature outfit.",
    "height": "Height not specified.",
    "hair_color": "Hair color missing.",
}


def _present(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, list):
        return any(str(item).strip() for item in value)
    return bool(str(value).strip())


def _block(data: dict, name: str) -> dict:
    block = data.get(name)
    return block if isinstance(block, dict) else {}


def _section_completeness(
    data: dict, block_name: str, fields: tuple[str, ...]
) -> tuple[int, list[str]]:
    block = _block(data, block_name)
    present = 0
    missing: list[str] = []
    for field_name in fields:
        if _present(block.get(field_name)):
            present += 1
        else:
            label = field_name.replace("_", " ")
            missing.append(_MISSING_MESSAGES.get(field_name, f"{label.capitalize()} missing."))
    percentage = round((present / len(fields)) * 100) if fields else 100
    return percentage, missing


@dataclass(frozen=True)
class DnaReadiness:
    """One `CharacterDna` record's completeness/governance snapshot --
    exactly the shape the Character DNA Dashboard (Task 4) renders."""

    identity_pct: int
    appearance_pct: int
    clothing_pct: int
    personality_pct: int
    voice_defaults_status: str
    generation_ready_pct: int
    missing: tuple[str, ...] = field(default_factory=tuple)


def compute_dna_readiness(data: dict) -> DnaReadiness:
    """Compute a `DnaReadiness` snapshot from a `CharacterDna`
    entity's raw `.data` dict. Never raises -- an empty/near-empty
    DNA record (the moment right after "Create Character DNA") simply
    scores low across every section, exactly matching Task 4's own
    "generation readiness should decrease appropriately until
    completed" acceptance criterion."""

    identity_pct, identity_missing = _section_completeness(data, "identity", _IDENTITY_FIELDS)
    biology_pct, biology_missing = _section_completeness(data, "biology", _BIOLOGY_FIELDS)
    body_pct, body_missing = _section_completeness(data, "appearance", _APPEARANCE_FIELDS)
    # "Appearance" on the dashboard covers both Biological Identity's
    # own physical fields and the Appearance sub-block -- averaged
    # together rather than shown as two separate rows, matching the
    # PRD's own four-row dashboard example (Identity/Appearance/
    # Clothing/Personality, not five).
    appearance_pct = round((biology_pct + body_pct) / 2)
    clothing_pct, clothing_missing = _section_completeness(data, "clothing", _CLOTHING_FIELDS)
    personality_pct, personality_missing = _section_completeness(
        data, "personality", _PERSONALITY_FIELDS
    )

    voice_missing_labels: list[str] = []
    for block_name, field_name, message in _VOICE_DEFAULT_FIELDS:
        if not _present(_block(data, block_name).get(field_name)):
            voice_missing_labels.append(message)
    if not voice_missing_labels:
        voice_status = "Ready"
    elif len(voice_missing_labels) == len(_VOICE_DEFAULT_FIELDS):
        voice_status = "Not started"
    else:
        # Mirrors the PRD's own dashboard example ("Voice Defaults:
        # Missing Accent") -- one short "Missing X" line, not the
        # full list.
        first = voice_missing_labels[0].removeprefix("Missing ").rstrip(".")
        voice_status = f"Missing {first}"

    generation_ready_pct = round(
        (identity_pct + appearance_pct + clothing_pct + personality_pct) / 4
    )

    missing = (
        *identity_missing,
        *biology_missing,
        *body_missing,
        *clothing_missing,
        *personality_missing,
    )

    return DnaReadiness(
        identity_pct=identity_pct,
        appearance_pct=appearance_pct,
        clothing_pct=clothing_pct,
        personality_pct=personality_pct,
        voice_defaults_status=voice_status,
        generation_ready_pct=generation_ready_pct,
        missing=missing,
    )
