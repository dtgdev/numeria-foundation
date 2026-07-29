"""Single authoritative controlled vocabulary for `CharacterReferenceSet`'s
governed `role` field (v1.5.0 -- "Character Reference Set Foundation").
Mirrors `numeria_forge.composition.vocabulary`'s own "single table,
many readers" convention: `CharacterReferenceSetValidator`'s own
`reference-set.invalid-role`/`reference-set.missing-required-role`
diagnostics and the `/api/character-reference-set/roles` endpoint the
frontend fetches to render its role picker both read from the two
names below. Never hand-duplicated in TypeScript.

Deliberately NOT enforced by `resolve_character_reference_set()`
itself (same split every other governed-vocabulary module in this
codebase already documents): resolution only requires `role` to be a
non-empty string, it never rejects an unrecognized value on vocabulary
grounds -- that's `CharacterReferenceSetValidator`'s job, raised as a
WARNING, not a hard failure that would make a reference set impossible
to resolve at all while someone is still assembling it.
"""

from __future__ import annotations

#: Every governed reference role, in the exact order the v1.5.0 spec
#: itself lists them in -- also the display order
#: `/api/character-reference-set/roles` returns them in and the order
#: a Studio role picker renders them in.
REFERENCE_ROLES: tuple[str, ...] = (
    "front_portrait",
    "three_quarter_view",
    "profile",
    "full_body",
    "expression_sheet",
    "costume_reference",
    "accessory_detail",
    "color_reference",
)

#: The one role every CharacterReferenceSet must carry to be
#: considered complete enough to actually govern generation --
#: "front_portrait" is the minimum authoritative visual reference the
#: v1.5.0 spec's own vision statement describes ("Use these published
#: canonical images as the authoritative visual references"). Every
#: other role is optional enrichment: a reference set with only a
#: front portrait can still resolve and be used, it just can't offer a
#: provider anything beyond that one canonical angle.
#: `CharacterReferenceSetValidator.MISSING_REQUIRED_ROLE_CODE` flags a
#: reference set missing this role as a WARNING, never a resolver-level
#: hard failure -- the same "resolver enforces the floor, validator
#: warns about completeness" split every other Bible-shaped type in
#: this codebase already follows.
REQUIRED_REFERENCE_ROLES: tuple[str, ...] = ("front_portrait",)
