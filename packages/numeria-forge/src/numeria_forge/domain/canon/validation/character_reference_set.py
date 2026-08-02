"""A CanonValidator for `CharacterReferenceSet` entities (v1.5.0 --
"Character Reference Set Foundation"). Mirrors
`ArtworkQualityProfileValidator`'s own split exactly:
`resolve_character_reference_set()` only ever raises on a *structural*
problem (entity missing, wrong status, a required field completely
absent, or a `references[]` entry pointing at a non-existent or
unpublished `ArtworkTake`) because it must be usable mid-authoring;
this validator instead flags *semantic* governance problems in an
otherwise-structurally-valid record -- a missing name, an ambiguous
per-Character "active" configuration, a duplicate or unrecognized
role, a missing recommended role, a dangling reference to an entity
that no longer exists at all -- the same "resolver enforces the
floor, validator warns about quality" split every prior Bible
validator in this codebase follows.

Two checks are deliberately broader than "per entity, in isolation":
`reference-set.multiple-active` is scoped *per Character* (unlike
`ArtworkQualityProfileValidator`'s own Foundation-wide
`quality-profile.multiple-defaults`) -- a Foundation may have several
Characters, each with its own at-most-one-active reference set, so
ambiguity for one Character's own reference sets says nothing about
any other Character's. `reference-set.orphaned-reference` scans every
`references[]` entry for a dangling `artwork_take_id` regardless of
whether that entity happens to also be unpublished (its own, distinct
`reference-set.unpublished-reference` check) -- "doesn't exist at all"
and "exists but isn't published yet" are different authoring
problems, worth two different diagnostic codes.

All WARNING, not ERROR, opt-in (`default_enabled=False`) -- same
reasoning every other brand-new-type validator in this codebase
follows: today only one proof-of-concept reference set exists in the
real Foundation, and nothing here should be build-blocking yet.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult
from numeria_forge.reference.vocabulary import REFERENCE_ROLES, REQUIRED_REFERENCE_ROLES

MISSING_NAME_CODE = "reference-set.missing-name"
INVALID_ACTIVE_CODE = "reference-set.invalid-active"
MULTIPLE_ACTIVE_CODE = "reference-set.multiple-active"
DUPLICATE_ROLE_CODE = "reference-set.duplicate-role"
INVALID_ROLE_CODE = "reference-set.invalid-role"
MISSING_REQUIRED_ROLE_CODE = "reference-set.missing-required-role"
UNPUBLISHED_REFERENCE_CODE = "reference-set.unpublished-reference"
ORPHANED_REFERENCE_CODE = "reference-set.orphaned-reference"
#: v3.7.0 -- "Hero Signature Portrait System" (Task 6, "Portrait
#: Governance"). WARNING only, opt-in like every other diagnostic in
#: this validator: a Character can have a published, portrait-slot
#: `signature_portrait` Artwork whose take the active reference set's
#: `front_portrait` role doesn't (yet) point to -- never auto-rewritten
#: (the same "resolver enforces the floor, validator warns" split this
#: whole module already follows), just surfaced so someone repoints it
#: through the Reference Set Studio.
STALE_SIGNATURE_PORTRAIT_CODE = "reference-set.stale-signature-portrait"


class CharacterReferenceSetValidator(CanonValidator):
    """Flag semantic governance problems in `CharacterReferenceSet`
    records: missing name, invalid/ambiguous per-Character `is_active`
    configuration, a duplicated or unrecognized `role`, a missing
    recommended role, a reference pointing at an unpublished or
    nonexistent `ArtworkTake`."""

    @property
    def name(self) -> str:
        return "canon.reference-set.governance"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        reference_sets = canon.by_type("CharacterReferenceSet")

        # Group active-CANON candidates per Character, so ambiguity is
        # only ever flagged among reference sets that actually belong
        # to the same Character -- never Foundation-wide.
        active_by_character: dict[str, list] = {}
        for entity in reference_sets:
            character = entity.data.get("character")
            character_id = (
                str(character.get("id") or "").strip()
                if isinstance(character, dict)
                else ""
            )
            if (
                character_id
                and entity.data.get("status") == "CANON"
                and entity.data.get("is_active") is True
            ):
                active_by_character.setdefault(character_id, []).append(entity)

        for entity in reference_sets:
            data = entity.data

            if not str(data.get("name") or "").strip():
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MISSING_NAME_CODE,
                        message=(
                            f"CharacterReferenceSet '{entity.id}' has no "
                            "`name` -- every reference set should be "
                            "named before it's relied on to guide real "
                            "artwork generation."
                        ),
                        location=entity.source_path,
                    )
                )

            is_active = data.get("is_active")
            if not isinstance(is_active, bool):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_ACTIVE_CODE,
                        message=(
                            f"CharacterReferenceSet '{entity.id}' has "
                            f"`is_active: {is_active!r}`, which must be "
                            "`true` or `false`."
                        ),
                        location=entity.source_path,
                    )
                )
            elif is_active and data.get("status") != "CANON":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=INVALID_ACTIVE_CODE,
                        message=(
                            f"CharacterReferenceSet '{entity.id}' has "
                            "`is_active: true` but status "
                            f"{data.get('status')!r}, not 'CANON' -- only "
                            "an already-reviewed reference set can be a "
                            "Character's active one."
                        ),
                        location=entity.source_path,
                    )
                )

            character = data.get("character")
            character_id = (
                str(character.get("id") or "").strip()
                if isinstance(character, dict)
                else ""
            )
            active_siblings = active_by_character.get(character_id, [])
            if len(active_siblings) > 1 and entity in active_siblings:
                other_ids = ", ".join(
                    sorted(
                        other.id for other in active_siblings if other.id != entity.id
                    )
                )
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=MULTIPLE_ACTIVE_CODE,
                        message=(
                            f"CharacterReferenceSet '{entity.id}' is "
                            "marked `is_active: true` for Character "
                            f"'{character_id}', but so is/are: {other_ids} "
                            "-- at most one CANON reference set should be "
                            "active per Character at a time; active "
                            "resolution will treat this as ambiguous (no "
                            "active set) until it's resolved."
                        ),
                        location=entity.source_path,
                    )
                )

            references = data.get("references")
            if isinstance(references, list):
                seen_roles: set[str] = set()
                duplicate_roles: set[str] = set()
                present_roles: set[str] = set()

                for reference in references:
                    if not isinstance(reference, dict):
                        continue

                    role = str(reference.get("role") or "").strip()
                    artwork_take_id = str(reference.get("artwork_take_id") or "").strip()

                    if role:
                        present_roles.add(role)
                        if role in seen_roles:
                            duplicate_roles.add(role)
                        seen_roles.add(role)

                        if role not in REFERENCE_ROLES:
                            diagnostics.append(
                                Diagnostic(
                                    severity=Severity.WARNING,
                                    code=INVALID_ROLE_CODE,
                                    message=(
                                        f"CharacterReferenceSet '{entity.id}' "
                                        f"has a reference with role "
                                        f"{role!r}, which isn't among "
                                        f"{list(REFERENCE_ROLES)} (this "
                                        "Foundation's own governed "
                                        "reference roles)."
                                    ),
                                    location=entity.source_path,
                                )
                            )

                    if artwork_take_id:
                        take_entity = canon.entities.get(artwork_take_id)
                        if take_entity is None or take_entity.type != "ArtworkTake":
                            diagnostics.append(
                                Diagnostic(
                                    severity=Severity.WARNING,
                                    code=ORPHANED_REFERENCE_CODE,
                                    message=(
                                        f"CharacterReferenceSet '{entity.id}' "
                                        f"references '{artwork_take_id}' for "
                                        f"role {role!r}, but no such "
                                        "ArtworkTake exists in the Canon."
                                    ),
                                    location=entity.source_path,
                                )
                            )
                        elif not take_entity.data.get("published"):
                            diagnostics.append(
                                Diagnostic(
                                    severity=Severity.WARNING,
                                    code=UNPUBLISHED_REFERENCE_CODE,
                                    message=(
                                        f"CharacterReferenceSet '{entity.id}' "
                                        f"references ArtworkTake "
                                        f"'{artwork_take_id}' for role "
                                        f"{role!r}, but that take is not "
                                        "published -- references must "
                                        "point only to published Artwork "
                                        "Takes."
                                    ),
                                    location=entity.source_path,
                                )
                            )

                for role in sorted(duplicate_roles):
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=DUPLICATE_ROLE_CODE,
                            message=(
                                f"CharacterReferenceSet '{entity.id}' has "
                                f"more than one reference for role "
                                f"{role!r} -- each governed role should "
                                "appear at most once per reference set."
                            ),
                            location=entity.source_path,
                        )
                    )

                missing_required = [
                    role for role in REQUIRED_REFERENCE_ROLES if role not in present_roles
                ]
                if missing_required:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=MISSING_REQUIRED_ROLE_CODE,
                            message=(
                                f"CharacterReferenceSet '{entity.id}' is "
                                f"missing required role(s) "
                                f"{missing_required} -- a reference set "
                                "without at least a front portrait offers "
                                "a provider no authoritative visual "
                                "reference at all."
                            ),
                            location=entity.source_path,
                        )
                    )

        # v3.7.0 -- "Hero Signature Portrait System" (Task 6). A
        # second, independent pass: for every Character with a
        # published, portrait-slot `signature_portrait` Artwork, check
        # whether that Character's active CANON reference set's
        # `front_portrait` role already points at one of that
        # Artwork's own published takes. This is deliberately a
        # separate pass from the per-entity loop above -- it reasons
        # about a *relationship* between two different entity types
        # (Artwork and CharacterReferenceSet), not a property of one
        # reference set in isolation.
        signature_portrait_artworks = [
            entity
            for entity in canon.by_type("Artwork")
            if entity.data.get("category") == "signature_portrait"
            and entity.data.get("portrait_slot") is True
            and entity.data.get("approval_status") == "approved"
        ]

        if signature_portrait_artworks:
            has_artwork_take = [
                relationship
                for relationship in canon.relationships()
                if relationship.data.get("type") == "HAS_ARTWORK_TAKE"
            ]

            active_reference_set_by_character: dict[str, object] = {}
            for character_id, siblings in active_by_character.items():
                if len(siblings) == 1:
                    active_reference_set_by_character[character_id] = siblings[0]

            for artwork in signature_portrait_artworks:
                character = artwork.data.get("character")
                character_id = (
                    str(character.get("id") or "").strip()
                    if isinstance(character, dict)
                    else ""
                )
                if not character_id:
                    continue

                reference_set = active_reference_set_by_character.get(character_id)
                if reference_set is None:
                    continue

                published_take_ids = {
                    relationship.data.get("target", {}).get("id")
                    for relationship in has_artwork_take
                    if relationship.data.get("source", {}).get("id") == artwork.id
                    and canon.entities.get(
                        relationship.data.get("target", {}).get("id", "")
                    )
                    is not None
                    and canon.entities[
                        relationship.data.get("target", {}).get("id")
                    ].data.get("published")
                    is True
                }
                if not published_take_ids:
                    continue

                references = reference_set.data.get("references")
                front_portrait_take_id = None
                if isinstance(references, list):
                    for reference in references:
                        if (
                            isinstance(reference, dict)
                            and reference.get("role") == "front_portrait"
                        ):
                            front_portrait_take_id = str(
                                reference.get("artwork_take_id") or ""
                            ).strip()
                            break

                if front_portrait_take_id not in published_take_ids:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=STALE_SIGNATURE_PORTRAIT_CODE,
                            message=(
                                f"Character '{character_id}' has a published, "
                                f"portrait-slot Hero Signature Portrait "
                                f"('{artwork.id}'), but its active "
                                f"CharacterReferenceSet '{reference_set.id}' "
                                "front_portrait role doesn't reference any of "
                                f"that Artwork's published takes "
                                f"({sorted(published_take_ids)}) -- the "
                                "canonical reference image future generation "
                                "governs against should be the published Hero "
                                "Signature Portrait."
                            ),
                            location=reference_set.source_path,
                        )
                    )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
