"""Character lifecycle validation (v0.33.0 -- "Validation Hardening").

"Lifecycle" was scoped down deliberately after design research ruled
out the obvious first guess. The real Canon has no draft/retired/
deprecated status vocabulary at all -- every one of the 123 real
`entity.yaml` files is `status: CANON` -- and `SemanticValidator`
(v0.14.0) already generically ERRORs on any entity whose `status` isn't
`CANON`, so a validator that re-checked status values would be a pure
duplicate over data that doesn't actually vary. (A single `status:
canonical` typo was found during design, but it lives in
`knowledge/concepts/derivative/concept.yaml` -- a legacy file not named
`entity.yaml`, which `CanonLoader` never loads; it isn't part of the
real, loaded Canon at all.)

What *does* genuinely vary, and *is* checkable: a Character's declared
`first_appearance` (or legacy `firstAppearance`). Confirmed via a full
read of every real Character entity: seven of nine declare it, in one
of two real shapes -- `first_appearance: {work_id: NUM-BOOK-######}`
(the current convention, six characters) or the legacy
`firstAppearance: {project: "..."}` (one character, `NUM-CHR-000001`,
naming a project string, not a Canon Book -- not this validator's
concern). `CrossReferenceIntegrityValidator` (this same version)
already flags a `work_id` that doesn't resolve to any real Book at all
(true for six of these seven characters today -- only `NUM-BOOK-000001`
has been authored). This validator adds the next, distinct check once
a `work_id` *does* resolve: reciprocity. If Character X claims Book Y
as its first appearance, Book Y's own `primary_characters` should list
X back -- a Character shouldn't have "arrived" in a story the story
itself doesn't know about. Deliberately does not re-flag a `work_id`
that fails to resolve at all (that's `CrossReferenceIntegrityValidator`'s
job -- reciprocity is meaningless to check against a Book that doesn't
exist).

Severity is WARNING: an unreciprocated first appearance is an authoring
gap worth a human's attention, not a structural break.

Verified against the real Canon: `NUM-CHR-000002`'s
`first_appearance.work_id` is `NUM-BOOK-000001`, and that Book's
`primary_characters` does include `NUM-CHR-000002` -- reciprocated,
clean. The other five real `work_id`-bearing characters currently
target Books that don't exist yet, so reciprocity is not evaluated for
them today (nothing to reciprocate against) -- this validator will
start doing real, additional work the moment Books 2-4 are authored and
those `work_id`s resolve.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult


def _work_id(entity_data: dict) -> str | None:
    for field_name in ("first_appearance", "firstAppearance"):
        appearance = entity_data.get(field_name)

        if isinstance(appearance, dict):
            work_id = appearance.get("work_id")

            if isinstance(work_id, str):
                return work_id

    return None


class CharacterLifecycleValidator(CanonValidator):
    """A Character's first-appearance Book, if it exists, should list
    that Character back in its own primary_characters."""

    @property
    def name(self) -> str:
        return "canon.character-lifecycle"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for character in canon.by_type("Character"):
            work_id = _work_id(character.data)

            if work_id is None:
                continue

            book = canon.entities.get(work_id)

            if book is None or book.type != "Book":
                # Not this validator's concern -- either a dangling
                # reference (CrossReferenceIntegrityValidator) or a
                # legacy non-Book field value (e.g. NUM-CHR-000001's
                # `firstAppearance.project`, which never reaches this
                # function at all since it has no `work_id` key).
                continue

            primary_characters = book.get("primary_characters") or ()

            if character.id not in primary_characters:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Character '{character.id}' declares its "
                            f"first appearance as Book '{book.id}', but "
                            f"that Book's primary_characters does not "
                            "list it back"
                        ),
                        location=character.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
