"""`ProjectReferenceValidator` -- cross-boundary PROJECT_REFERENCES
integrity (v0.80.0 -- "Project References").

Deliberately does *not* re-test missing-target or wrong-type-target
cases -- those are `RelationshipValidator`'s job once
`PROJECT_REFERENCES` is ontology-registered (see
`ProjectReferenceValidator`'s own module docstring). This file only
exercises the genuinely new semantic: does the referenced entity
belong to a *different* Project than the one referencing it.

No ontology file is needed here -- `ProjectReferenceValidator` never
consults the ontology, only each relationship's `type` field and each
target entity's own `project` pointer -- so these tests build a bare
`Canon` directly, the same lightweight pattern
`tests/domain/canon/validation/test_relationships.py` uses.
"""

from __future__ import annotations

from pathlib import Path

from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation import CanonSeverity
from numeria_forge.domain.canon.validation.project_reference import (
    ProjectReferenceValidator,
)

from .conftest import context_for, make_entity


def test_no_project_references_passes(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001", "Character", "knowledge/characters/x/entity.yaml"
    )

    diagnostics = ProjectReferenceValidator().validate(context_for(canon)).diagnostics
    assert diagnostics == ()


def test_reference_to_global_entity_passes(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-PROJ-000001"] = make_entity(
        "NUM-PROJ-000001", "Project", "knowledge/projects/a/entity.yaml"
    )
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001", "Character", "knowledge/characters/x/entity.yaml"
    )
    canon.entities["NUM-REL-000001"] = make_entity(
        "NUM-REL-000001",
        "PROJECT_REFERENCES",
        "knowledge/relationships/x/entity.yaml",
        source={"id": "NUM-PROJ-000001", "type": "Project"},
        target={"id": "NUM-CHR-000001", "type": "Character"},
    )

    diagnostics = ProjectReferenceValidator().validate(context_for(canon)).diagnostics
    assert diagnostics == ()


def test_reference_to_entity_local_to_same_project_warns(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-PROJ-000001"] = make_entity(
        "NUM-PROJ-000001", "Project", "knowledge/projects/a/entity.yaml"
    )
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/x/entity.yaml",
        project={"id": "NUM-PROJ-000001"},
    )
    canon.entities["NUM-REL-000001"] = make_entity(
        "NUM-REL-000001",
        "PROJECT_REFERENCES",
        "knowledge/relationships/x/entity.yaml",
        source={"id": "NUM-PROJ-000001", "type": "Project"},
        target={"id": "NUM-CHR-000001", "type": "Character"},
    )

    diagnostics = ProjectReferenceValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert diagnostics[0].severity is CanonSeverity.WARNING
    assert diagnostics[0].code == "canon.project-reference.redundant-local-reference"
    assert "NUM-PROJ-000001" in diagnostics[0].message
    assert "NUM-CHR-000001" in diagnostics[0].message


def test_reference_to_entity_local_to_different_project_errors(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-PROJ-000001"] = make_entity(
        "NUM-PROJ-000001", "Project", "knowledge/projects/a/entity.yaml"
    )
    canon.entities["NUM-PROJ-000002"] = make_entity(
        "NUM-PROJ-000002", "Project", "knowledge/projects/b/entity.yaml"
    )
    canon.entities["NUM-CHR-000001"] = make_entity(
        "NUM-CHR-000001",
        "Character",
        "knowledge/characters/x/entity.yaml",
        project={"id": "NUM-PROJ-000002"},
    )
    canon.entities["NUM-REL-000001"] = make_entity(
        "NUM-REL-000001",
        "PROJECT_REFERENCES",
        "knowledge/relationships/x/entity.yaml",
        source={"id": "NUM-PROJ-000001", "type": "Project"},
        target={"id": "NUM-CHR-000001", "type": "Character"},
    )

    diagnostics = ProjectReferenceValidator().validate(context_for(canon)).diagnostics

    assert len(diagnostics) == 1
    assert diagnostics[0].severity is CanonSeverity.ERROR
    assert diagnostics[0].code == "canon.project-reference.cross-boundary-reference"
    assert "NUM-PROJ-000001" in diagnostics[0].message
    assert "NUM-CHR-000001" in diagnostics[0].message
    assert "NUM-PROJ-000002" in diagnostics[0].message


def test_reference_to_missing_target_is_silently_skipped(tmp_path: Path) -> None:
    """A dangling target is `RelationshipValidator`'s `TARGET_NOT_FOUND`
    to report, not this validator's -- confirms no double-reporting."""

    canon = Canon(root=tmp_path)

    canon.entities["NUM-PROJ-000001"] = make_entity(
        "NUM-PROJ-000001", "Project", "knowledge/projects/a/entity.yaml"
    )
    canon.entities["NUM-REL-000001"] = make_entity(
        "NUM-REL-000001",
        "PROJECT_REFERENCES",
        "knowledge/relationships/x/entity.yaml",
        source={"id": "NUM-PROJ-000001", "type": "Project"},
        target={"id": "NUM-CHR-999999", "type": "Character"},
    )

    diagnostics = ProjectReferenceValidator().validate(context_for(canon)).diagnostics
    assert diagnostics == ()


def test_non_project_references_relationships_are_ignored(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)

    canon.entities["NUM-CON-000001"] = make_entity(
        "NUM-CON-000001", "Concept", "knowledge/concepts/a/entity.yaml"
    )
    canon.entities["NUM-CON-000002"] = make_entity(
        "NUM-CON-000002",
        "Concept",
        "knowledge/concepts/b/entity.yaml",
        project={"id": "NUM-PROJ-000099"},
    )
    canon.entities["NUM-REL-000001"] = make_entity(
        "NUM-REL-000001",
        "REQUIRES",
        "knowledge/relationships/x/entity.yaml",
        source={"id": "NUM-CON-000001", "type": "Concept"},
        target={"id": "NUM-CON-000002", "type": "Concept"},
    )

    diagnostics = ProjectReferenceValidator().validate(context_for(canon)).diagnostics
    assert diagnostics == ()
