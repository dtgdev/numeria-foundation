"""The Character Identity Lock Rule (v1.6.8 -- "Character Diversity
Attributes"): "Once a Character is published, any change to
identity-defining appearance attributes (such as skin tone, facial
structure, hair texture, signature hairstyle, or other core visual
traits) requires creating a new Character or a formal Canon revision.
Routine regeneration must reproduce the published identity exactly."

This module holds only the mechanism, deliberately shared by both
enforcement points so they can never drift out of sync:

    `numeria_forge.artwork.pipeline.publish_take()` -- the moment an
    Artwork Take generated from a given `CharacterAppearance` first
    goes live is the moment that Appearance Bible's identity-defining
    fields get locked (see that function's own docstring for the
    exact hook). A later `publish_take()` call for a *different* take
    built from the *same, already-locked* Appearance re-checks the
    checksum and refuses to publish if it no longer matches -- the
    hard, always-on half of this rule.

    `CharacterIdentityLockValidator` -- an opt-in `forge validate`
    check that re-derives the same checksum from a
    `CharacterAppearance`'s current on-disk fields and flags any
    mismatch against its own recorded `identity_lock.checksum` as an
    ERROR, so drift is visible on every validation run, not only the
    next time someone happens to publish a take.

Deliberately *not* every governed field: `build`/`smile`/
`expression_range`/`accessories`/`forbidden`/`description` describe
how a Character is posed or accessorized in one particular take, not
who they structurally *are* -- an Appearance Bible is free to keep
refining those without tripping the lock. `hair`/`eyes`/`face_shape`/
`skin_tone`/`height` (the five original v1.2.0 governed fields) plus
the two new v1.6.8 `diversity_attributes.hair_texture`/
`diversity_attributes.body_type` fields are the ones the product
feedback that motivated this rule named explicitly (skin tone, facial
structure, hair texture, signature hairstyle, "other core visual
traits") -- exactly `IDENTITY_DEFINING_FIELDS`/
`IDENTITY_DEFINING_DIVERSITY_FIELDS` below.

v1.9.0 -- "Character Diversity Attributes" (extension) adds six more
`diversity_attributes` sub-fields to `IDENTITY_DEFINING_DIVERSITY_
FIELDS`: `eye_shape`, `age_range`, `hair_style`, `nose_profile`,
`jaw_shape`, `facial_hair` -- every new field this release adds that
reads as "facial structure," "signature hairstyle," or "other core
visual trait" per the rule's own wording. `hair_length`/`lips`/
`cheekbones`/`freckles` deliberately stay outside the lock: a haircut
or a subtle change in styling notes shouldn't force a new Character or
formal revision the way a change to *structural* facial features
would -- the same "how this Character is depicted, not who they are"
line `disability_traits`/`cultural_signifiers`/`accessories`/
`forbidden` already draw.
"""

from __future__ import annotations

import hashlib
import json

#: Top-level `CharacterAppearance` fields this rule treats as
#: identity-defining -- see the module docstring for why this is a
#: subset of every governed field, not all of them.
IDENTITY_DEFINING_FIELDS: tuple[str, ...] = (
    "hair",
    "eyes",
    "face_shape",
    "skin_tone",
    "height",
)

#: Sub-fields of the optional `diversity_attributes` block this rule
#: also treats as identity-defining -- `hair_texture`/`body_type`
#: only (the two closed-vocabulary fields); `disability_traits`/
#: `cultural_signifiers` stay outside the lock, the same "how this
#: Character is depicted, not who they are" reasoning that keeps
#: `accessories`/`forbidden` outside it too.
IDENTITY_DEFINING_DIVERSITY_FIELDS: tuple[str, ...] = (
    "hair_texture",
    "body_type",
    #: v1.9.0 additions -- see the module docstring for why these six
    #: (and not the other four v1.9.0 fields) are identity-defining.
    "eye_shape",
    "age_range",
    "hair_style",
    "nose_profile",
    "jaw_shape",
    "facial_hair",
)


def identity_snapshot(data: dict) -> dict[str, str]:
    """The exact, ordered set of identity-defining field values read
    off one `CharacterAppearance` entity's raw `.data` dict -- the
    value `compute_identity_checksum()` hashes. Exposed separately
    (not just folded into that function) so a diagnostic message can
    show *which* field actually changed, not only that the checksum
    no longer matches."""

    snapshot = {
        field_name: str(data.get(field_name) or "").strip()
        for field_name in IDENTITY_DEFINING_FIELDS
    }

    diversity = data.get("diversity_attributes")
    diversity = diversity if isinstance(diversity, dict) else {}
    for field_name in IDENTITY_DEFINING_DIVERSITY_FIELDS:
        snapshot[f"diversity_attributes.{field_name}"] = str(
            diversity.get(field_name) or ""
        ).strip()

    return snapshot


def compute_identity_checksum(data: dict) -> str:
    """A deterministic sha256 hex digest over `identity_snapshot(data)`
    -- stable across process runs and machines (canonical JSON, sorted
    keys, no whitespace), the same "unaffected by dict insertion
    order" property `content_hash` threading elsewhere in this
    codebase already relies on. Two `CharacterAppearance` records with
    identical identity-defining field values always produce the same
    checksum, whatever else differs between them (name, id,
    build/smile/accessories, ...)."""

    canonical = json.dumps(identity_snapshot(data), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
