"""A CanonValidator flagging Scene entities with no `FEATURES_CHARACTER`
participation data at all (v1.7.0 -- "Canon-Governed Character-Scene
Selection").

The Artwork Studio's Character-Artwork Scene picker and
`artwork.pipeline.generate_take()`'s own enforcement both resolve
"which Scenes does this Character appear in" exclusively through
`KnowledgeQuery.scenes_for_character()` -- which walks the existing
`FEATURES_CHARACTER` relationship (Scene -> Character, registered in
the ontology since v0.19.0), never a Scene's name, summary, or any
other free text. That is a deliberate compatibility trade-off: a Scene
authored before this convention existed, or authored without ever
adding a `FEATURES_CHARACTER` edge, simply has no discoverable
Characters -- it does not get automatically linked through guessing.

This validator is the visibility half of that trade-off: it flags
every Scene with zero incoming `FEATURES_CHARACTER` relationships, so
authors can see (and fix, via Scene Planning Studio or a direct
Relationship record) exactly which Scenes still need participation
data, without that gap ever silently blocking a compile. WARNING, not
ERROR -- a Scene missing participation data is incomplete, not
invalid Canon -- and opt-in (`default_enabled=False`), the same
"opt-in until more real content exists to prove it out" convention
every brand-new validator in this codebase follows, even though (as of
this release) all 18 real Scenes already have complete participation
data and this validator produces zero diagnostics against the real
Foundation."""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "story.character-participation-missing"


class StoryCharacterParticipationValidator(CanonValidator):
    """Flag any Scene with zero incoming `FEATURES_CHARACTER`
    relationships -- a Scene no Character can be filtered to in the
    Artwork Studio's Scene picker, and no Character-scoped generation
    can target via `scene_plan_id` today."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        featured_scene_ids: set[str] = set()
        for relationship in canon.relationships():
            if relationship.type != "FEATURES_CHARACTER":
                continue
            source_id = str((relationship.get("source") or {}).get("id") or "")
            if source_id:
                featured_scene_ids.add(source_id)

        for scene in canon.by_type("Scene"):
            if scene.id in featured_scene_ids:
                continue

            diagnostics.append(
                Diagnostic(
                    severity=Severity.WARNING,
                    code=DIAGNOSTIC_CODE,
                    message=(
                        f"Scene '{scene.id}' ({scene.get('name') or scene.id}) "
                        "has no `FEATURES_CHARACTER` relationship pointing at "
                        "it, so no Character can be filtered to it in the "
                        "Artwork Studio's Scene picker or targeted via "
                        "`scene_plan_id` in Character-scoped generation. "
                        "Add a FEATURES_CHARACTER relationship for each "
                        "Character that canonically appears in this Scene."
                    ),
                    location=scene.source_path,
                )
            )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
