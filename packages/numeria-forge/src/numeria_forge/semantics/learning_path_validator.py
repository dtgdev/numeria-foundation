"""A CanonValidator that catches silently-broken learning paths (v0.21.0).

Deliberately narrow, and deliberately *not* a re-implementation of
cycle detection: `DependencyGraphValidator` already reports every
cycle among ontology-declared `acyclic: true` relationship types, and
`RelationshipValidator` already reports every reference to a
nonexistent entity. Duplicating either of those under a new name would
just be noise for the same root cause under a different code.

What neither of those catches is a specific, real failure mode of
`KnowledgeQuery.learning_path()` / `.prerequisites_of()`
(`docs/architecture/CANONICAL_KNOWLEDGE_MODEL.md`): both silently
return `()` -- not an error, not an exception -- whenever the
relationship type they're walking isn't correctly scoped by
`traversal` in the ontology (v0.19.0 -- "Views over One Canon"), even
when the underlying `SemanticGraph` has real, valid prerequisite
edges. A Concept can have a perfectly good `REQUIRES` edge to another
Concept and still produce an empty learning path, with no diagnostic
anywhere, if the ontology entry for `REQUIRES` is missing `traversal:
learning` (a copy-paste or authoring mistake when adding a new
relationship type). That is what this validator exists to catch:

1. Any relationship type declared both `acyclic: true` (i.e. intended
   to form a dependency chain, the same flag `DependencyGraphValidator`
   checks for cycles) and `category: learning`, but with no
   `traversal` set -- the exact misconfiguration that silently breaks
   `acyclic_type_names(traversal="learning")`, and therefore
   `learning_path()`/`prerequisites_of()`, for that type. Deliberately
   scoped to `acyclic: true` types only: most `category: learning`
   relationship types (`TEACHES_CONCEPT`, `PART_OF_LESSON`, ...) are
   membership/instance edges queried via `related()`, not ordered
   dependency chains -- they were never meant to need `traversal` in
   the first place, and flagging them would be a false alarm, not a
   real defect. Confirmed against the real Canon's ontology: only
   `REQUIRES` and `FOLLOWS_SCENE` are `acyclic: true` today, and both
   already declare `traversal` correctly.
2. Any Concept with at least one outgoing edge of a `traversal:
   learning` relationship type in the raw `SemanticGraph`, where
   `KnowledgeQuery.prerequisites_of()` nonetheless returns an empty
   result -- a direct, concrete instance of the query layer silently
   disagreeing with the graph it's supposed to be querying.

Both are ERROR severity: unlike an orphaned entity or a missing Scene,
there is no legitimate reason for either of these to occur on a
correctly-authored Canon -- they indicate the query layer's contract
("this relationship type will produce a usable path") is broken.
"""

from __future__ import annotations

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult
from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.semantics.graph import SemanticGraph
from numeria_forge.semantics.ontology import OntologyError, RelationshipOntology

DIAGNOSTIC_CODE = "canon.semantics.invalid-learning-path"


class LearningPathValidator(CanonValidator):
    """Report ontology misconfigurations and query/graph inconsistencies
    that would silently break `KnowledgeQuery.learning_path()` /
    `.prerequisites_of()`."""

    #: v0.35.0 -- "Diagnostics": an ontology misconfiguration and a
    #: query/graph inconsistency are different findings that used to
    #: share DIAGNOSTIC_CODE.
    _MISSING_TRAVERSAL = f"{DIAGNOSTIC_CODE}.missing-traversal"
    _QUERY_GRAPH_MISMATCH = f"{DIAGNOSTIC_CODE}.query-graph-mismatch"

    @property
    def name(self) -> str:
        return DIAGNOSTIC_CODE

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon

        try:
            ontology = RelationshipOntology.load_from_knowledge_root(canon.root)
        except OntologyError:
            # RelationshipValidator already surfaces a missing/malformed
            # ontology file as its own diagnostic -- duplicating that
            # here would be noise for the same root cause.
            return ValidationResult(validator=self.name, diagnostics=())

        diagnostics: list[Diagnostic] = []

        for relationship_type in ontology:
            if (
                relationship_type.acyclic
                and relationship_type.category == "learning"
                and not relationship_type.traversal
            ):
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.ERROR,
                        code=self._MISSING_TRAVERSAL,
                        message=(
                            f"relationship type '{relationship_type.name}' is "
                            "declared acyclic: true, category: learning, "
                            "but has no traversal set -- learning_path()/"
                            "prerequisites_of() will silently return "
                            "nothing for it. Add `traversal: learning` "
                            "to its ontology entry."
                        ),
                        location=ontology.path,
                    )
                )

        learning_types = set(ontology.acyclic_type_names(traversal="learning"))

        if learning_types:
            graph = SemanticGraph.build_from_canon(canon)
            query = KnowledgeQuery(canon=canon, graph=graph, ontology=ontology)

            for concept in canon.by_type("Concept"):
                has_learning_edge = bool(
                    graph.outgoing(concept.id, types=learning_types)
                )

                if has_learning_edge and query.prerequisites_of(concept.id) == ():
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.ERROR,
                            code=self._QUERY_GRAPH_MISMATCH,
                            message=(
                                f"'{concept.id}' has at least one outgoing "
                                "learning-traversal relationship in the "
                                "graph, but prerequisites_of() returned "
                                "no results -- the query layer is out of "
                                "sync with the graph for this entity."
                            ),
                            location=concept.source_path,
                        )
                    )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
