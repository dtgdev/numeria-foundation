"""Tests for LearningPathValidator (v0.21.0 -- "Canon Validator").

The validator's second check (query/graph inconsistency: a Concept has
a learning-traversal edge in the raw graph but `prerequisites_of()`
returns nothing anyway) is a defensive consistency check with no easy
way to construct a failing case through normal ontology/Canon
authoring -- if `traversal` is missing, `acyclic_type_names(traversal=
"learning")` is empty and the check never runs at all (that's check
#1's job); if `traversal` is present, the query layer and the graph
agree by construction. Only check #1 (the actual, real misconfiguration
this validator was built to catch) and the "correctly configured, no
false positives" path are tested here.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation import ValidationContext
from numeria_forge.semantics.learning_path_validator import LearningPathValidator

from .conftest import make_entity, requires_edge, write_ontology

MISCONFIGURED_ONTOLOGY = """
version: "1.0.0"
status: CANON

relationship_types:
  REQUIRES:
    source: Concept
    target: Concept
    acyclic: true
    category: learning
""".strip()


def concept(entity_id: str):
    return make_entity(
        entity_id, "Concept", f"knowledge/concepts/{entity_id}/entity.yaml"
    )


def test_correctly_configured_ontology_produces_no_diagnostics(
    tmp_path: Path,
) -> None:
    write_ontology(tmp_path)  # ONTOLOGY_WITH_ACYCLIC_REQUIRES: traversal set
    canon = Canon(root=tmp_path)

    for entity_id in ("NUM-CON-000001", "NUM-CON-000002"):
        canon.entities[entity_id] = concept(entity_id)

    canon.entities["NUM-REL-000001"] = requires_edge(
        "NUM-REL-000001", "NUM-CON-000001", "NUM-CON-000002"
    )

    result = LearningPathValidator().validate(ValidationContext(canon=canon))

    assert result.success
    assert result.diagnostics == ()


def test_acyclic_learning_type_missing_traversal_is_an_error(
    tmp_path: Path,
) -> None:
    write_ontology(tmp_path, MISCONFIGURED_ONTOLOGY)
    canon = Canon(root=tmp_path)

    for entity_id in ("NUM-CON-000001", "NUM-CON-000002"):
        canon.entities[entity_id] = concept(entity_id)

    canon.entities["NUM-REL-000001"] = requires_edge(
        "NUM-REL-000001", "NUM-CON-000001", "NUM-CON-000002"
    )

    result = LearningPathValidator().validate(ValidationContext(canon=canon))

    assert result.success is False
    assert len(result.diagnostics) == 1
    diagnostic = result.diagnostics[0]
    assert diagnostic.severity is Severity.ERROR
    # v0.35.0 -- "Diagnostics": per-finding code.
    assert diagnostic.code == "canon.semantics.invalid-learning-path.missing-traversal"
    assert "REQUIRES" in diagnostic.message
    assert "traversal" in diagnostic.message


def test_non_acyclic_learning_category_types_are_not_checked(
    tmp_path: Path,
) -> None:
    # TEACHES_CONCEPT-shaped types (category: learning, not acyclic --
    # a membership edge, not a dependency chain) must not be flagged
    # just for lacking `traversal` -- they were never meant to have
    # one. This is the exact false-alarm the validator's `acyclic`
    # guard exists to avoid; confirmed against the real Canon's
    # ontology during development (see the validator's docstring).
    ontology_text = """
version: "1.0.0"
status: CANON

relationship_types:
  TEACHES_CONCEPT:
    source: Lesson
    target: Concept
    category: learning
""".strip()
    write_ontology(tmp_path, ontology_text)
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CON-000001"] = concept("NUM-CON-000001")

    result = LearningPathValidator().validate(ValidationContext(canon=canon))

    assert result.success
    assert result.diagnostics == ()


def test_missing_ontology_file_is_silently_skipped(tmp_path: Path) -> None:
    # Same reasoning as DependencyGraphValidator's equivalent test --
    # RelationshipValidator already surfaces a missing ontology file.
    canon = Canon(root=tmp_path)
    canon.entities["NUM-CON-000001"] = concept("NUM-CON-000001")

    result = LearningPathValidator().validate(ValidationContext(canon=canon))

    assert result.success
    assert result.diagnostics == ()
