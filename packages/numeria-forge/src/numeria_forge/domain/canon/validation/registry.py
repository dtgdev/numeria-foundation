"""Factory for the standard set of canon validators."""

from __future__ import annotations

from numeria_forge.domain.canon.validation.base import CanonValidator

from .canon_law import CanonLawValidator
from .canon_rules import CanonRulesValidator
from .duplicate_id import DuplicateIdValidator
from .duplicate_slug import DuplicateSlugValidator
from .entity_schema import EntitySchemaValidator
from .id_only_reference import IdOnlyReferenceValidator
from .identity import IdentityValidator
from .illustration import IllustrationValidator
from .load_integrity import LoadIntegrityValidator
from .relationships import RelationshipValidator
from .semantic import SemanticValidator


def create_default_canon_validators() -> tuple[CanonValidator, ...]:
    """Create the standard set of canon validators shipped with Forge,
    roughly in pipeline order: load integrity, identity (duplicate ID,
    schema, ID format, Canon Law #1, duplicate slug), references (Canon
    Law #3, cross-reference), business rules, semantics, then the
    v0.21.0 ("Canon Validator") educational-quality checks.

    v0.21.0 promotes `DependencyGraphValidator` and
    `OrphanedEntityValidator` (both v0.17.0-era `semantics` validators,
    previously reachable only via `forge graph validate`) into this
    default set, and adds three new ones: `LearningPathValidator`
    (semantics), `LessonValidator` (lessons), `IllustrationValidator`
    (here). None of the newly-added checks raise the real Foundation's
    own Canon to failure today -- verified against the real repo
    before promoting them (cycles: none; orphans: 4, all WARNING;
    illustration: WARNING, not ERROR, precisely because most real
    Characters don't have `artwork_prompt` yet -- see
    `IllustrationValidator`'s docstring).
    """

    from numeria_forge.lessons.validator import LessonValidator
    from numeria_forge.semantics.learning_path_validator import LearningPathValidator
    from numeria_forge.semantics.orphan_validator import OrphanedEntityValidator
    from numeria_forge.semantics.validator import DependencyGraphValidator

    return (
        LoadIntegrityValidator(),
        DuplicateIdValidator(),
        EntitySchemaValidator(),
        IdentityValidator(),
        CanonLawValidator(),
        DuplicateSlugValidator(),
        IdOnlyReferenceValidator(),
        RelationshipValidator(),
        CanonRulesValidator(),
        SemanticValidator(),
        DependencyGraphValidator(),
        OrphanedEntityValidator(),
        LearningPathValidator(),
        LessonValidator(),
        IllustrationValidator(),
    )
