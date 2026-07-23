"""A CanonValidator wrapping `resolve_lesson` (v0.21.0 -- "Canon Validator").

Before v0.21.0, "a Lesson missing its Concept or LearningObjective"
was only ever visible during `forge compile`, buried inside
`CompileLessonsStage` -- a Lesson author had to actually run a full
compile to discover it. `LessonValidator` lifts the exact same check
(via the same `resolve_lesson`, not a reimplementation of it) into the
Canon Validation Engine, so `forge validate` reports it too, without
needing to generate or publish anything.

Builds its own `CanonicalKnowledgeModel` from `context.canon`, the
same way `DependencyGraphValidator` and `LearningPathValidator` build
their own `SemanticGraph`/`RelationshipOntology` -- `ValidationContext`
carries only `canon`, so every validator that needs graph/ontology
data builds it itself. This does mean the graph gets rebuilt once per
graph-dependent validator during one `forge validate` run; harmless
today (a `forge validate` invocation isn't on any hot path), and
consistent with how the other v0.21.0 validators already work rather
than introducing a special case for this one.
"""

from __future__ import annotations

from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult
from numeria_forge.knowledge.model import CanonicalKnowledgeModel
from numeria_forge.lessons.resolver import resolve_lesson
from numeria_forge.semantics.ontology import OntologyError, RelationshipOntology


class LessonValidator(CanonValidator):
    """Report every Lesson whose dependency graph doesn't resolve --
    same diagnostics `resolve_lesson` already produces, surfaced
    through `forge validate` as well as `forge compile`."""

    @property
    def name(self) -> str:
        return "canon.lessons.orphan"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon

        try:
            ontology = RelationshipOntology.load_from_knowledge_root(canon.root)
        except OntologyError:
            # RelationshipValidator already surfaces a missing/malformed
            # ontology file as its own diagnostic.
            return ValidationResult(validator=self.name, diagnostics=())

        model = CanonicalKnowledgeModel.build(canon, ontology)

        diagnostics = tuple(
            diagnostic
            for lesson in canon.by_type("Lesson")
            for diagnostic in resolve_lesson(lesson, model.query).diagnostics
        )

        return ValidationResult(validator=self.name, diagnostics=diagnostics)
