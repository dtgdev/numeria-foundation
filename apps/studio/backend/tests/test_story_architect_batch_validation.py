"""Regression test for v4.21.1: `_validate_batch()` must construct
phantom Canon entities with loader-equivalent semantics.

The bug: the phantom snapshot used the batch tuple's entity *kind*
label ("Relationship", used for directory routing) as each phantom's
`type`, instead of the entity's own `data["type"]` the way the real
`CanonLoader` does. Because `CanonEntity.is_relationship` is
path-based, every phantom relationship still reached
`RelationshipValidator` -- which then read `.type == "Relationship"`
and emitted "unknown relationship type 'Relationship'" once per scene
edge, blocking "Approve Blueprint & Create Story" even though the
YAML the batch would actually write was always a valid, registered
`PART_OF_BOOK`.

This test protects every batch-publish workflow that validates
not-yet-persisted relationship entities, not just Story Studio.
Nothing here writes to disk -- `_validate_batch()` only builds an
in-memory merged snapshot.
"""

from __future__ import annotations

from pathlib import Path

from app.services.story_architect_service import story_architect_service


def _make_batch() -> list[tuple[str, str, dict, Path]]:
    """A minimal Book + Scene + PART_OF_BOOK batch shaped exactly like
    `_build_batch()`'s output (same tuple layout, same data fields that
    matter here), with IDs that collide with nothing real."""
    book_id = "NUM-BOOK-999901"
    scene_id = "NUM-SCN-999901"
    rel_id = "NUM-REL-999901"

    book_data = {
        "id": book_id,
        "slug": "test-batch-validation-book",
        "name": "Batch Validation Test Book",
        "type": "Book",
        "status": "CANON",
        "version": "1.0.0",
        "summary": "A phantom book used only inside _validate_batch tests.",
    }
    scene_data = {
        "id": scene_id,
        "slug": "test-batch-validation-scene",
        "name": "Batch Validation Test Scene",
        "type": "Scene",
        "status": "CANON",
        "version": "1.0.0",
        "summary": "A phantom scene used only inside _validate_batch tests.",
        "book": {"id": book_id, "type": "Book"},
    }
    rel_data = {
        "id": rel_id,
        "type": "PART_OF_BOOK",
        "status": "CANON",
        "version": "1.0.0",
        "source": {"id": scene_id, "type": "Scene"},
        "target": {"id": book_id, "type": "Book"},
        "description": "Phantom relationship for _validate_batch tests.",
    }

    return [
        (
            book_id,
            "Book",
            book_data,
            Path("knowledge") / "books" / f"{book_id}-test" / "entity.yaml",
        ),
        (
            scene_id,
            "Scene",
            scene_data,
            Path("knowledge") / "scenes" / f"{scene_id}-test" / "entity.yaml",
        ),
        (
            rel_id,
            "Relationship",
            rel_data,
            Path("knowledge") / "relationships" / f"{rel_id}-test" / "entity.yaml",
        ),
    ]


def test_validate_batch_preserves_relationship_semantic_type() -> None:
    """A batch whose relationship uses a registered ontology type
    (PART_OF_BOOK) must produce ZERO "unknown relationship type"
    diagnostics. Before v4.21.1 this emitted exactly one per
    relationship, carrying the kind label 'Relationship'."""
    diagnostics = story_architect_service._validate_batch(_make_batch())

    unknown = [
        d
        for d in diagnostics
        if "unknown relationship type" in str(d.get("message", ""))
    ]
    assert unknown == [], (
        "phantom snapshot lost the relationship's semantic type "
        f"(loader parity broken): {unknown}"
    )
