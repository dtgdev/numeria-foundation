"""A CanonValidator for a genuinely new domain concept (v0.21.0 --
"Canon Validator"): whether a Character has an illustration prompt.

Unlike every other v0.21.0 validator, this one has no pre-existing
logic to lift or promote -- "missing illustrations" was net-new,
requiring a real domain-modeling decision before any validation logic
could be written. That decision, made by surveying the real Canon
rather than inventing a schema from scratch:

`artwork_prompt` is the only illustration-adjacent field with any
real precedent -- it already exists in practice (1 of 10 real
Character `entity.yaml` files has it today), and it's already a
first-class, API-enforced field in Numeria Studio's Character creation
flow (`apps/studio/backend/app/models/creator.py`,
`creator_service.py` rejects a Character draft with no
`artwork_prompt`). Nothing else came close: no `image_prompt`/
`art_prompt` field exists anywhere in the real repo, `visual_identity`
exists but is an unstructured, inconsistently-shaped dict used by only
two non-Character entity types, and `CHARACTER_CARD.md.j2`'s "Visual
Symbols" section is freeform prose, not backed by a field at all.

Scoped to Character only for the same reason the Lesson Compiler
shipped three of nine proposed output files in v0.20.0: build what
maps to real, already-in-use data, not what the field name merely
suggests other entity types might someday also want. Extending this
to Scene, Artifact, or Region -- and deciding what "illustration"
means for each -- is real, separate design work, not assumed here.

WARNING, not ERROR: 9 of 10 real Characters don't have `artwork_prompt`
today. Making this an ERROR would fail `forge validate`/`forge
compile` against the real Foundation immediately -- exactly the
"promoting a check to default validation broke the Canon" mistake
`docs/architecture/LESSON_COMPILER.md`'s "no orphan lessons" design
was careful to avoid for Scenes. An illustration prompt is something
worth surfacing so an author knows it's missing, not something that
should block a build.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.illustration.missing"


class IllustrationValidator(CanonValidator):
    """Report every Character entity with no non-empty `artwork_prompt`."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon

        diagnostics = tuple(
            Diagnostic(
                severity=Severity.WARNING,
                code=self.name,
                message=(
                    f"Character '{character.id}' has no artwork_prompt -- "
                    "no illustration can be generated for it yet."
                ),
                location=character.source_path,
            )
            for character in canon.by_type("Character")
            if not (character.get("artwork_prompt") or "").strip()
        )

        return ValidationResult(validator=self.name, diagnostics=diagnostics)
