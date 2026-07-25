"""A CanonValidator for the Production Planning Canon (v0.48.0).

Scope, honestly stated: `EntitySchemaValidator` already enforces that
every Shot/Page has a non-empty `scene` field and every Sequence has a
non-empty `scene` field (see `REQUIRED_FIELDS_BY_TYPE` in
`domain/canon/prefixes.py`), and `RelationshipValidator` already
enforces that every relationship's declared source/target types match
what `relationship-types.yaml` allows. Neither of those checks the one
thing this validator exists for: whether the *embedded* `scene`
pointer on a Shot/Page and the *graph* edge (`HAS_SHOT`/`HAS_PAGE`,
the relationship entities `KnowledgeQuery.related()` actually walks)
agree that the entity belongs to a Scene. Production Planning Canon
deliberately dual-models every parent/child link this way -- an
embedded field for direct access, a relationship entity for graph
traversal (the same convention Scene's own `book`/`location` fields
already follow) -- and nothing else in the validator suite checks that
the two halves of that dual model were both actually authored. A Shot
with a `scene: {id: ...}` field but no `HAS_SHOT` relationship entity
would render fine directly (`_entity_view` falls back gracefully) but
silently vanish from every Studio/Build-Explorer view that reaches it
by walking the graph from its Scene outward, which is every real
consumer this Canon has.

This is also the only validator that checks a Sequence actually
groups at least one Shot -- "grouping shots" is the first item in the
user's own "Responsible for" list for Sequence, and an empty Sequence
is a real, easy-to-make authoring mistake (create the Sequence, forget
to point any Shot's `PART_OF_SEQUENCE` edge at it).

Deliberately NOT checked here: Asset being unused by any Shot or Page.
Assets are explicitly reusable/library content (`docs/architecture/
PRODUCTION_PLANNING_CANON.md`) -- an Asset authored ahead of the Shot
that will eventually use it is the normal, healthy case, not a gap,
the same way `Realm` was registered in `prefixes.py` ahead of any Realm
content existing.

WARNING, not ERROR, for the same reason `IllustrationValidator` is a
WARNING: this is new-in-v0.48.0 content most of the real Canon won't
have yet (today, only the Scene 1 proof-of-concept does), so treating
a missing edge as build-blocking would fail `forge compile` against
the real Foundation immediately. Opt-in (`default_enabled=False`) in
`CanonValidatorRegistry` for the same reason -- promote it once
Production Planning content covers more than one scene.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

DIAGNOSTIC_CODE = "canon.production-planning.orphaned"

#: (child entity type, relationship type whose target should be the
#: child) -- a Shot/Page with no matching relationship entity has an
#: embedded `scene` pointer with no graph edge behind it.
_PARENTED_TYPES: tuple[tuple[str, str], ...] = (
    ("Shot", "HAS_SHOT"),
    ("Page", "HAS_PAGE"),
)


class ProductionPlanningValidator(CanonValidator):
    """Flag Shot/Page entities missing their Scene graph edge, and
    Sequence entities that group zero Shots."""

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        for child_type, relationship_type in _PARENTED_TYPES:
            parented_ids = {
                relationship.get("target", {}).get("id")
                for relationship in canon.by_type(relationship_type)
            }

            for child in canon.by_type(child_type):
                if child.id not in parented_ids:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self.name,
                            message=(
                                f"{child_type} '{child.id}' has no "
                                f"{relationship_type} relationship -- it "
                                "won't be reachable by walking the graph "
                                "from its Scene, even though its `scene` "
                                "field points at one."
                            ),
                            location=child.source_path,
                        )
                    )

        shots_grouped: dict[str, int] = {}
        for relationship in canon.by_type("PART_OF_SEQUENCE"):
            sequence_id = relationship.get("target", {}).get("id")
            if sequence_id:
                shots_grouped[sequence_id] = shots_grouped.get(sequence_id, 0) + 1

        for sequence in canon.by_type("Sequence"):
            if shots_grouped.get(sequence.id, 0) == 0:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self.name,
                        message=(
                            f"Sequence '{sequence.id}' groups zero Shots -- "
                            "no PART_OF_SEQUENCE relationship targets it."
                        ),
                        location=sequence.source_path,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
