"""Synthetic FIX- Canon roots for the integrity tests (all under tmp_path)."""

from __future__ import annotations

from pathlib import Path

import pytest

from integrity_helpers import ONTOLOGY, _assert_synthetic, relationship_yaml, write_entity, write_ledger

@pytest.fixture
def make_root(tmp_path: Path):
    def _make(name: str = "repo", *, ledger: list[str] | None = None) -> Path:
        root = tmp_path / name
        (root / "knowledge" / "ontology").mkdir(parents=True)
        (root / "knowledge" / "ontology" / "relationship-types.yaml").write_text(ONTOLOGY, encoding="utf-8")
        _assert_synthetic(root)
        if ledger is not None:
            write_ledger(root, ledger)
        return root

    return _make


@pytest.fixture
def basic_root(make_root):
    """Two characters, a location, a book, a scene and two relationships."""

    root = make_root()
    write_entity(root, "characters", "FIX-CHR-000001", "ada", "type: Character\nname: Ada\n")
    write_entity(root, "characters", "FIX-CHR-000002", "bo", "type: Character\nname: Bo\n")
    write_entity(root, "locations", "FIX-LOC-000001", "hill", "type: Location\nname: Hill\n")
    write_entity(root, "books", "FIX-BOOK-000001", "one", "type: Book\ntitle: One\n")
    write_entity(root, "scenes", "FIX-SCN-000001", "start", "type: Scene\ntitle: Start\n")
    rel = root / "knowledge" / "relationships" / "FIX-REL-000001-ada-lives-at-hill" / "entity.yaml"
    rel.parent.mkdir(parents=True)
    rel.write_text(relationship_yaml("FIX-REL-000001", "LIVES_AT", "FIX-CHR-000001", "FIX-LOC-000001"))
    rel2 = root / "knowledge" / "relationships" / "FIX-REL-000002-start-part-of-one" / "entity.yaml"
    rel2.parent.mkdir(parents=True)
    rel2.write_text(relationship_yaml("FIX-REL-000002", "PART_OF_BOOK", "FIX-SCN-000001", "FIX-BOOK-000001"))
    write_ledger(
        root,
        [
            "FIX-BOOK-000001",
            "FIX-CHR-000001",
            "FIX-CHR-000002",
            "FIX-LOC-000001",
            "FIX-REL-000001",
            "FIX-REL-000002",
            "FIX-SCN-000001",
        ],
    )
    return root
