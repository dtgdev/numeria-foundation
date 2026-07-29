"""Request/response models for `/api/character-reference-set` (v1.5.0 --
"Character Reference Set Foundation"). Mirrors `app.models.
character_appearance`'s own shape field-for-field -- same per-Character
scoping, same Metadata/Governed Fields/Resolved Specification/
Diagnostics/Usage split the Bible Studio pattern already establishes.

The one structural difference from every prior Bible: a
`CharacterReferenceSet`'s governed content isn't a flat set of scalar
fields, it's a list of `{role, artwork_take_id}` pointers into already-
published `ArtworkTake` records elsewhere in Canon -- so this module
also defines `PublishedTakeOption`, the shape the Studio's reference
picker reads to offer only Canon-legal choices (published takes for
the selected Character), never an arbitrary upload.
"""

from __future__ import annotations

from pydantic import BaseModel


class CharacterOption(BaseModel):
    """A minimal Character reference for the Studio's "which Character
    is this Reference Set for" picker -- id/name only."""

    id: str
    name: str


class PublishedTakeOption(BaseModel):
    """One published `ArtworkTake` a Studio reference picker can offer
    for a given Character -- exactly the Canon Rule the v1.5.0 spec
    itself states: references may point only at Published Artwork
    Takes, never arbitrary uploaded images. `has_checksum` is surfaced
    separately from `published` because a take can be published yet
    still predate the checksum-provenance pipeline (a real, observed
    case in this Foundation) -- such a take is Canon-legal to look at
    but will fail `resolve_character_reference_set()` if selected."""

    take_id: str
    label: str
    artwork_id: str
    character_id: str
    checksum: str = ""
    has_checksum: bool = False


class ReferenceEntry(BaseModel):
    """One governed `references[]` pointer -- `role` plus the
    `ArtworkTake` id it names. `checksum`/`take_label`/`published` are
    read-only enrichment (resolved fresh from the referenced take each
    request), never written back -- the entity's own on-disk record
    only ever stores `role`/`artwork_take_id`."""

    role: str
    artwork_take_id: str
    checksum: str = ""
    take_label: str = ""
    published: bool = False


class CharacterReferenceSetSummary(BaseModel):
    id: str
    name: str
    status: str
    character_id: str
    character_name: str
    #: The record's own authored `is_active` field.
    is_active: bool
    #: True iff this is the one unambiguous CANON+active
    #: CharacterReferenceSet for `character_id` -- mirrors
    #: `find_active_reference_set_for_character()` exactly; distinct
    #: from `is_active` because two records can both be authored
    #: `is_active: true` for the same Character, in which case
    #: resolution treats *both* as ambiguous (`is_effective_active`
    #: false for either).
    is_effective_active: bool


class CharacterReferenceSetGovernedFields(BaseModel):
    """Every field `resolve_character_reference_set()` reads, plus
    `references` -- the shape the Studio's "edit governed fields" form
    both reads from and writes back."""

    name: str
    character_id: str = ""
    is_active: bool = False
    references: list[ReferenceEntry] = []


class ResolvedReferenceAssetModel(BaseModel):
    role: str
    artwork_take_id: str
    checksum: str
    image_path: str


class ResolvedReferenceSetModel(BaseModel):
    reference_set_id: str
    character_id: str
    name: str
    references: list[ResolvedReferenceAssetModel]
    version: str


class CharacterReferenceSetUsageItem(BaseModel):
    """One `ArtworkTake` that was actually generated with this
    Reference Set, read from that take's own recorded
    `generation.reference_set_id` provenance -- mirrors
    `CharacterAppearanceUsageItem` exactly, never a static
    "compatible with" claim."""

    take_id: str
    label: str
    approval_status: str
    published: bool


class CharacterReferenceSetDetail(BaseModel):
    id: str
    status: str
    is_active: bool
    is_effective_active: bool
    fields: CharacterReferenceSetGovernedFields
    #: Present iff `resolve_character_reference_set()` succeeds --
    #: absent (not an error response) while a Reference Set is still
    #: being assembled.
    resolved: ResolvedReferenceSetModel | None = None
    #: `resolve_character_reference_set()`'s own structural error
    #: message, when `resolved` is absent.
    resolution_error: str | None = None
    #: `CharacterReferenceSetValidator`'s own semantic warnings for
    #: this one entity.
    validation_warnings: list[str] = []
    usage: list[CharacterReferenceSetUsageItem] = []


class CreateCharacterReferenceSetRequest(BaseModel):
    fields: CharacterReferenceSetGovernedFields


class UpdateCharacterReferenceSetRequest(BaseModel):
    fields: CharacterReferenceSetGovernedFields
