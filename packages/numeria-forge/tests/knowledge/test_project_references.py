"""`KnowledgeQuery.for_project()` (v0.80.0 -- "Project References").

Deliberately does not extend `tests/knowledge/conftest.py`'s shared
`model` fixture -- that fixture predates Workspace/Project/
PROJECT_REFERENCES entirely (see its own docstring), and every other
test file in this directory already assumes its specific REQUIRES/
FOLLOWS_SCENE shape. Building a separate, self-contained fixture here
keeps this file's Workspace/Project concerns from leaking into (or
being constrained by) that shared one.

Fixture shape:

    NUM-WS-000001 (Workspace)
      NUM-PROJ-000001 (Project "Alpha")
        local: NUM-CON-000001 (Concept, project-scoped to Alpha)
        references: NUM-BOOK-000001 (global Book)
      NUM-PROJ-000002 (Project "Beta", unrelated)
        local: NUM-CON-000002 (Concept, project-scoped to Beta)

    NUM-BOOK-000001 (Book, global)
      --HAS_PAGE (production)--> NUM-PAGE-000001 (BookPage, global)
      --FEATURES (narrative)--> NUM-CHR-000001 (Character, global)

`HAS_PAGE` is `category: production`, so it's included in
`for_project()`'s transitive-dependency walk -- proving a referenced
Book pulls in its Page. `FEATURES` is `category: narrative`,
deliberately *not* in `_DEPENDENCY_CATEGORIES`, so the Character it
points to must stay excluded -- proving the walk is bounded to
production/publishing edges rather than sprawling through the whole
narrative graph (the risk this design explicitly avoids, see
`for_project()`'s module-level docstring).

NUM-CHR-000002 is a second, fully unrelated global Character with no
edges to anything above -- present purely to confirm `for_project()`
doesn't just return "everything global" by accident.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from numeria_forge.knowledge import CanonicalKnowledgeModel


def _write_entity(directory: Path, **fields: object) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


def _write_relationship(
    directory: Path,
    *,
    rel_id: str,
    rel_type: str,
    source_id: str,
    source_type: str,
    target_id: str,
    target_type: str,
) -> None:
    _write_entity(
        directory,
        id=rel_id,
        type=rel_type,
        status="CANON",
        version="1.0.0",
        source={"id": source_id, "type": source_type},
        target={"id": target_id, "type": target_type},
    )


def _knowledge_root(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge"

    _write_entity(
        root / "workspaces" / "alpha-ws",
        id="NUM-WS-000001", type="Workspace", status="CANON", version="1.0.0",
        name="Main Workspace", slug="main-workspace",
    )
    _write_entity(
        root / "projects" / "alpha",
        id="NUM-PROJ-000001", type="Project", status="CANON", version="1.0.0",
        name="Alpha", slug="alpha", workspace={"id": "NUM-WS-000001"},
    )
    _write_entity(
        root / "projects" / "beta",
        id="NUM-PROJ-000002", type="Project", status="CANON", version="1.0.0",
        name="Beta", slug="beta", workspace={"id": "NUM-WS-000001"},
    )

    _write_entity(
        root / "concepts" / "alpha-local",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name="Alpha-Local Concept", project={"id": "NUM-PROJ-000001"},
    )
    _write_entity(
        root / "concepts" / "beta-local",
        id="NUM-CON-000002", type="Concept", status="CANON", version="1.0.0",
        name="Beta-Local Concept", project={"id": "NUM-PROJ-000002"},
    )

    _write_entity(
        root / "books" / "book-one",
        id="NUM-BOOK-000001", type="Book", status="CANON", version="1.0.0",
        name="Book One",
    )
    _write_entity(
        root / "book_pages" / "page-one",
        id="NUM-PAGE-000001", type="BookPage", status="CANON", version="1.0.0",
        name="Page One",
    )
    _write_entity(
        root / "characters" / "featured",
        id="NUM-CHR-000001", type="Character", status="CANON", version="1.0.0",
        name="Featured Character",
    )
    _write_entity(
        root / "characters" / "unrelated",
        id="NUM-CHR-000002", type="Character", status="CANON", version="1.0.0",
        name="Unrelated Character",
    )

    _write_relationship(
        root / "relationships" / "alpha-references-book",
        rel_id="NUM-REL-000001", rel_type="PROJECT_REFERENCES",
        source_id="NUM-PROJ-000001", source_type="Project",
        target_id="NUM-BOOK-000001", target_type="Book",
    )
    _write_relationship(
        root / "relationships" / "book-has-page",
        rel_id="NUM-REL-000002", rel_type="HAS_PAGE",
        source_id="NUM-BOOK-000001", source_type="Book",
        target_id="NUM-PAGE-000001", target_type="BookPage",
    )
    _write_relationship(
        root / "relationships" / "book-features-character",
        rel_id="NUM-REL-000003", rel_type="FEATURES",
        source_id="NUM-BOOK-000001", source_type="Book",
        target_id="NUM-CHR-000001", target_type="Character",
    )

    ontology_dir = root / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        """
version: "1.0.0"
status: CANON

relationship_types:
  PROJECT_REFERENCES:
    source: Project
    target: [Concept, Book, BookPage, Character]
    category: platform
  HAS_PAGE:
    source: Book
    target: BookPage
    category: production
  FEATURES:
    source: Book
    target: Character
    category: narrative
""".strip(),
        encoding="utf-8",
    )

    return root


@pytest.fixture
def model(tmp_path: Path) -> CanonicalKnowledgeModel:
    return CanonicalKnowledgeModel.build_from_root(_knowledge_root(tmp_path))


def test_for_project_returns_local_referenced_and_dependencies(
    model: CanonicalKnowledgeModel,
) -> None:
    composition = model.query.for_project("NUM-PROJ-000001")

    assert [entity.id for entity in composition.local] == ["NUM-CON-000001"]
    assert [entity.id for entity in composition.referenced] == ["NUM-BOOK-000001"]
    assert [entity.id for entity in composition.dependencies] == ["NUM-PAGE-000001"]


def test_for_project_dependency_walk_excludes_narrative_edges(
    model: CanonicalKnowledgeModel,
) -> None:
    """`FEATURES` is `category: narrative`, not in
    `_DEPENDENCY_CATEGORIES` -- the referenced Book's Character must
    not leak into `dependencies` even though a real edge connects
    them, proving the walk is scoped to production/publishing only."""

    composition = model.query.for_project("NUM-PROJ-000001")

    dependency_ids = {entity.id for entity in composition.dependencies}
    assert "NUM-CHR-000001" not in dependency_ids


def test_for_project_excludes_unrelated_global_and_other_project_local(
    model: CanonicalKnowledgeModel,
) -> None:
    composition = model.query.for_project("NUM-PROJ-000001")

    all_ids = {entity.id for entity in composition.all}
    assert "NUM-CHR-000002" not in all_ids  # unrelated global entity
    assert "NUM-CON-000002" not in all_ids  # Beta's local entity


def test_for_project_all_dedupes_and_sorts(model: CanonicalKnowledgeModel) -> None:
    composition = model.query.for_project("NUM-PROJ-000001")

    ids = [entity.id for entity in composition.all]
    assert ids == sorted(ids)
    assert len(ids) == len(set(ids))
    assert ids == ["NUM-BOOK-000001", "NUM-CON-000001", "NUM-PAGE-000001"]


def test_for_project_with_no_references_returns_only_local(
    model: CanonicalKnowledgeModel,
) -> None:
    composition = model.query.for_project("NUM-PROJ-000002")

    assert [entity.id for entity in composition.local] == ["NUM-CON-000002"]
    assert composition.referenced == ()
    assert composition.dependencies == ()


def test_for_project_unknown_project_returns_empty(
    model: CanonicalKnowledgeModel,
) -> None:
    composition = model.query.for_project("NUM-PROJ-999999")

    assert composition.local == ()
    assert composition.referenced == ()
    assert composition.dependencies == ()


def test_in_project_stays_broad_and_unaffected_by_for_project(
    model: CanonicalKnowledgeModel,
) -> None:
    """The v0.80.0 brief's explicit requirement #6: `in_project()`'s
    existing broad behavior is preserved. It should still surface
    every global entity (including the unrelated Character and the
    Book) alongside Alpha's local Concept -- a much wider set than
    `for_project()`'s strict composition above."""

    visible_ids = {entity.id for entity in model.query.in_project("NUM-PROJ-000001")}

    assert "NUM-CHR-000002" in visible_ids  # globally visible, not referenced
    assert "NUM-CHR-000001" in visible_ids  # globally visible
    assert "NUM-CON-000001" in visible_ids  # Alpha's own local entity
    assert "NUM-CON-000002" not in visible_ids  # Beta's local entity, not visible
