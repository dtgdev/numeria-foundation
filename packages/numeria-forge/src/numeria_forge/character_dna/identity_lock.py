"""The Character DNA Identity Lock Rule (v2.7.0 -- "Character DNA
Studio", Task 2 -- "Identity Lock and Canon Governance"): "Once a
character has approved artwork or published stories," the ten fields
the PRD lists under "Immutable DNA" become identity-locked --
`species`, `gender`, `ethnicity`, `age_category`, `approximate_age`,
`skin_tone`, `height`, `mathematical_symbol`, `galaxy`, `constellation`.
Everything else on a `CharacterDna` (Task 2's own "Mutable Fields"
list -- biography, motivation, speech style, favorite quote,
accessories, current outfit, hair length, facial expression -- plus
every Clothing Identity field) stays freely editable without a DNA
revision.

Mirrors `numeria_forge.appearance.identity_lock`'s own mechanism
exactly (a deterministic sha256 checksum over a named-field snapshot),
deliberately kept in its own module for the same reason that one is:
so both enforcement points -- a future `publish_take()`-style hook and
`CharacterDnaValidator`'s own opt-in checksum-mismatch check -- read
one shared, un-driftable definition of "identity-defining."
"""

from __future__ import annotations

import hashlib
import json

#: Dotted paths into the ten Task-2 "Immutable DNA" fields, read off a
#: `CharacterDna` entity's raw `.data` dict. Three live under
#: `identity` (the fields with no equivalent anywhere in
#: `CharacterAppearance`), the rest under `biology`/`appearance`.
LOCKED_FIELDS: tuple[tuple[str, str], ...] = (
    ("biology", "species"),
    ("biology", "gender"),
    ("biology", "ethnicity"),
    ("biology", "age_category"),
    ("biology", "approximate_age"),
    ("appearance", "skin_tone"),
    ("appearance", "height"),
    ("identity", "mathematical_symbol"),
    ("identity", "galaxy"),
    ("identity", "constellation"),
)


def identity_snapshot(data: dict) -> dict[str, str]:
    """The exact, ordered set of locked field values read off one
    `CharacterDna` entity's raw `.data` dict -- the value
    `compute_identity_checksum()` hashes. Exposed separately so a
    diagnostic can show *which* field actually changed."""

    snapshot: dict[str, str] = {}
    for block_name, field_name in LOCKED_FIELDS:
        block = data.get(block_name)
        block = block if isinstance(block, dict) else {}
        snapshot[f"{block_name}.{field_name}"] = str(block.get(field_name) or "").strip()
    return snapshot


def compute_identity_checksum(data: dict) -> str:
    """A deterministic sha256 hex digest over `identity_snapshot(data)`
    -- stable across process runs and machines (canonical JSON, sorted
    keys, no whitespace). Two `CharacterDna` records with identical
    locked-field values always produce the same checksum, whatever
    else differs between them."""

    canonical = json.dumps(identity_snapshot(data), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def locked_field_changed(before: dict, after: dict) -> tuple[str, ...]:
    """Every locked field (dotted `block.field` name) whose value
    differs between `before` and `after` -- empty iff no locked field
    changed. Used by the workflow layer to render the PRD's own
    refusal message ("This Character DNA is part of published Canon.
    Changing it requires a Character DNA Revision.") with the specific
    field(s) that triggered it."""

    before_snapshot = identity_snapshot(before)
    after_snapshot = identity_snapshot(after)
    return tuple(
        name for name, value in after_snapshot.items() if before_snapshot.get(name) != value
    )
