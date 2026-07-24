"""Cross-book consistency validation (v0.33.0 -- "Validation
Hardening").

A `Book` entity declares its own cast/setting up front --
`primary_characters`, `primary_location` -- separate from what its
`Scene`s actually contain (`participants`, `location`). Nothing
previously checked that these two declarations agree.
`CrossReferenceIntegrityValidator` (this same version) checks that
every ID a `Book` declares actually *exists*; this validator checks
something one level further: that a `Book`'s declared cast is actually
*used* somewhere within that same book's own Scenes, rather than being
a stale or aspirational list. This is deliberately about a single
book's *internal* consistency (its own declaration vs. its own scenes)
-- not, despite the "cross-book" name inherited from the roadmap
bullet, about comparing multiple books to each other, since the real
Canon has only ever had one authored `Book`
(`NUM-BOOK-000001`) to check this against; comparing across books is
architecturally ready (nothing here assumes a single-book Canon) but
has no real second book to exercise it against yet.

Severity is WARNING, not ERROR: a `primary_characters`/`primary_location`
entry with no matching scene usage yet is a real content smell (worth a
human's attention -- did you forget to write that scene, or forget to
update the declaration?) but not a structural break the way a dangling
ID reference is, matching `StoryValidator`/`OrphanedEntityValidator`'s
same reasoning for why a Canon genuinely still being authored shouldn't
hard-fail on this.

Verified against the real Canon (v0.33.0 design pass): `NUM-BOOK-000001`
declares `primary_characters: [NUM-CHR-000001, NUM-CHR-000002]` and
`primary_location: [NUM-LOC-000001]`; all three appear in at least one
of its six real Scenes' `participants`/`location`. Clean today -- this
validator is ready for the day a Book's declared cast drifts from its
scenes, not reporting a backlog of pre-existing findings.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult


def _reference_id(value: object) -> str | None:
    """Accepts both real reference shapes seen in the Canon: a bare ID
    string, or a `{"id": ...}` mapping (with or without a `type` key --
    real `Scene.book`/`Scene.location` omit `type`)."""

    if isinstance(value, str):
        return value

    if isinstance(value, dict) and isinstance(value.get("id"), str):
        return value["id"]

    return None


class CrossBookConsistencyValidator(CanonValidator):
    """A Book's declared primary_characters/primary_location must each
    appear in at least one of that Book's own Scenes."""

    #: v0.35.0 -- "Diagnostics": an unused declared character and an
    #: unused declared location are different findings.
    _CHARACTER_NOT_USED_IN_SCENES = (
        "canon.cross-book-consistency.character-not-used-in-scenes"
    )
    _LOCATION_NOT_USED_IN_SCENES = (
        "canon.cross-book-consistency.location-not-used-in-scenes"
    )

    @property
    def name(self) -> str:
        return "canon.cross-book-consistency"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        scenes = canon.by_type("Scene")

        for book in canon.by_type("Book"):
            book_scenes = [
                scene
                for scene in scenes
                if _reference_id(scene.get("book")) == book.id
            ]

            used_character_ids = {
                participant
                for scene in book_scenes
                for participant in scene.get("participants") or ()
                if isinstance(participant, str)
            }
            used_location_ids = {
                location_id
                for scene in book_scenes
                for location_id in (
                    (_reference_id(scene.get("location")),)
                )
                if location_id
            }

            for character_id in book.get("primary_characters") or ():
                if character_id not in used_character_ids:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self._CHARACTER_NOT_USED_IN_SCENES,
                            message=(
                                f"Book '{book.id}' declares "
                                f"primary_characters includes "
                                f"'{character_id}', but no Scene "
                                f"belonging to this Book lists it as a "
                                "participant"
                            ),
                            location=book.source_path,
                        )
                    )

            for location_id in book.get("primary_location") or ():
                if location_id not in used_location_ids:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self._LOCATION_NOT_USED_IN_SCENES,
                            message=(
                                f"Book '{book.id}' declares "
                                f"primary_location includes "
                                f"'{location_id}', but no Scene "
                                "belonging to this Book is set there"
                            ),
                            location=book.source_path,
                        )
                    )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
