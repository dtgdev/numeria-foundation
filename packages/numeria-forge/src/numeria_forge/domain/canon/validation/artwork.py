"""A CanonValidator for the Artwork Pipeline Foundation (v0.52.0).

Same dual-model gap `ProductionPlanningValidator` closes for Shot/Page,
applied to Artwork: every Artwork record carries an embedded
`character: {id: ...}` pointer field *and* should have a matching
`HAS_ARTWORK` relationship entity (Character -> Artwork) for graph
traversal. An Artwork with the field but no edge would render fine
directly but never surface in a Character-outward gallery walk, which
is the only real consumer this Canon has (`_entity_view`'s Character
branch resolves its Artwork gallery via `query.related()`, not by
scanning every Artwork for a matching `character.id`).

Two more checks specific to how Artwork's fields are actually meant to
be used, not shared with the Shot/Page/Sequence template:

- `portrait_slot: true` is a claim that this record is the character's
  *current, presentable* visual identity -- Character Studio's hero
  header resolves it directly. A `portrait_slot: true` record that is
  still `approval_status: draft` would put unapproved art in the hero
  header, which defeats the entire "approved vs. draft status" bullet
  the release brief asked for.
- At most one `portrait_slot: true` (+ approved) record per character.
  Two would make "the" portrait ambiguous -- which one Character
  Studio's header should resolve to.

Both are WARNING, not ERROR, for the same reason every other
brand-new-type validator in this codebase is opt-in and non-blocking
(`IllustrationValidator`, `ProductionPlanningValidator`): today only a
handful of proof-of-concept characters have any Artwork at all, so
treating a gap as build-blocking would fail `forge compile` against
the real Foundation immediately. Opt-in (`default_enabled=False`) in
`CanonValidatorRegistry`, to be promoted once Artwork content covers
more than a handful of characters -- the same promotion path
`ProductionPlanningValidator`/`StoryValidator` were given.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.artwork.orphaned"
PORTRAIT_APPROVAL_CODE = "canon.artwork.unapproved-portrait"
PORTRAIT_AMBIGUOUS_CODE = "canon.artwork.ambiguous-portrait"


class ArtworkValidator(CanonValidator):
    """Flag Artwork entities missing their Character graph edge,
    portrait-slot records that aren't approved, and characters with
    more than one approved portrait-slot record."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        parented_ids = {
            relationship.get("target", {}).get("id")
            for relationship in canon.by_type("HAS_ARTWORK")
        }

        approved_portraits_by_character: dict[str, list[str]] = {}

        for artwork in canon.by_type("Artwork"):
            if artwork.id not in parented_ids:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Artwork '{artwork.id}' has no HAS_ARTWORK "
                            "relationship -- it won't be reachable by "
                            "walking the graph from its Character, even "
                            "though its `character` field points at one."
                        ),
                        location=artwork.source_path,
                    )
                )

            portrait_slot = bool(artwork.data.get("portrait_slot", False))
            approval_status = artwork.data.get("approval_status")

            if portrait_slot and approval_status != "approved":
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=PORTRAIT_APPROVAL_CODE,
                        message=(
                            f"Artwork '{artwork.id}' has `portrait_slot: "
                            "true` but `approval_status: "
                            f"{approval_status!r}` -- a character's live "
                            "portrait should be approved, not draft."
                        ),
                        location=artwork.source_path,
                    )
                )
            elif portrait_slot and approval_status == "approved":
                character_id = artwork.data.get("character", {}).get("id")
                if character_id:
                    approved_portraits_by_character.setdefault(
                        character_id, []
                    ).append(artwork.id)

        for character_id, artwork_ids in approved_portraits_by_character.items():
            if len(artwork_ids) > 1:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=PORTRAIT_AMBIGUOUS_CODE,
                        message=(
                            f"Character '{character_id}' has "
                            f"{len(artwork_ids)} approved `portrait_slot: "
                            f"true` Artwork records ({', '.join(sorted(artwork_ids))}) "
                            "-- exactly one should be the live portrait."
                        ),
                        location=None,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
