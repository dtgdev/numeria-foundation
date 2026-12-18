"""A small synthetic Numeria foundation for backend tests (canon-write-integrity §8).

Every record here is invented for tests. No real Canon record is read or
copied; only the ontology files (schema, not Canon records) are copied
from the repository. The root lives under pytest's ``tmp_path``, inside
the OS temp folder, and the Studio is pointed at it with
``NUMERIA_CANON_ROOT``, so reads, writes, the ledger and build output
all stay there.

IDs use the registered ``NUM-`` prefixes, because the Canon validators
check an ID's prefix against its type; the records' names and text are
marked as synthetic fixtures.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import yaml

REPOSITORY = Path(__file__).resolve().parents[4]

_MANIFEST = {
    "schema_version": "1.0",
    "foundation": {"id": "fix-foundation", "name": "FIX Synthetic Foundation", "version": "0.0.1"},
    "knowledge_root": "knowledge",
    "package_workspaces": [],
}


def _base(record_id: str, record_type: str, **fields) -> dict:
    data = {"id": record_id, "type": record_type, "status": "CANON", "version": "1.0.0"}
    data.update(fields)
    return data


RECORDS: list[tuple[str, dict]] = [
    ("books/NUM-BOOK-000001-fix-book", _base("NUM-BOOK-000001", "Book", title="FIX Book One", name="FIX Book One")),
    ("characters/NUM-CHR-000001-fix-hero", _base("NUM-CHR-000001", "Character", name="FIX Hero", role="FIX hero role")),
    ("locations/NUM-LOC-000001-fix-hill", _base("NUM-LOC-000001", "Location", name="FIX Hill")),
    ("concepts/NUM-CON-000001-fix-counting", _base("NUM-CON-000001", "Concept", name="FIX Counting")),
    ("concepts/NUM-CON-000002-fix-adding", _base("NUM-CON-000002", "Concept", name="FIX Adding")),
    ("concepts/NUM-CON-000003-fix-multiplying", _base("NUM-CON-000003", "Concept", name="FIX Multiplying")),
    (
        "learning-objectives/NUM-LO-000001-fix-objective",
        _base("NUM-LO-000001", "LearningObjective", name="FIX Objective", objective="FIX objective text.", grade_band="Early"),
    ),
    (
        "lessons/NUM-LESSON-000001-fix-lesson",
        _base(
            "NUM-LESSON-000001",
            "Lesson",
            name="FIX Lesson",
            grade_band="Early",
            primary_concept={"id": "NUM-CON-000001"},
            primary_learning_objective={"id": "NUM-LO-000001"},
        ),
    ),
    ("scenes/NUM-SCN-000001-fix-opening", _base("NUM-SCN-000001", "Scene", name="FIX Opening", book={"id": "NUM-BOOK-000001"})),
]

RELATIONSHIPS: list[tuple[str, str, str, str, str, str]] = [
    ("NUM-REL-000001", "LIVES_AT", "NUM-CHR-000001", "Character", "NUM-LOC-000001", "Location"),
    ("NUM-REL-000002", "REQUIRES", "NUM-CON-000002", "Concept", "NUM-CON-000001", "Concept"),
    ("NUM-REL-000003", "REQUIRES", "NUM-CON-000003", "Concept", "NUM-CON-000002", "Concept"),
    ("NUM-REL-000004", "PART_OF_BOOK", "NUM-SCN-000001", "Scene", "NUM-BOOK-000001", "Book"),
    ("NUM-REL-000005", "TEACHES_CONCEPT", "NUM-LESSON-000001", "Lesson", "NUM-CON-000001", "Concept"),
    ("NUM-REL-000006", "TEACHES_OBJECTIVE", "NUM-LESSON-000001", "Lesson", "NUM-LO-000001", "LearningObjective"),
]


def build(root: Path, *, with_git: bool = False) -> Path:
    """Create the synthetic foundation at ``root`` and return it."""

    knowledge = root / "knowledge"
    (knowledge / "ontology").mkdir(parents=True)
    for name in ("relationship-types.yaml", "entity-types.yaml"):
        source = REPOSITORY / "knowledge" / "ontology" / name
        if source.is_file():
            shutil.copyfile(source, knowledge / "ontology" / name)
    (root / "numeria.yaml").write_text(yaml.safe_dump(_MANIFEST, sort_keys=False), encoding="utf-8")

    for folder, data in RECORDS:
        path = knowledge / folder / "entity.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    for rel_id, rel_type, source, source_type, target, target_type in RELATIONSHIPS:
        path = knowledge / "relationships" / f"{rel_id}-{rel_type.lower()}" / "entity.yaml"
        path.parent.mkdir(parents=True)
        data = _base(
            rel_id,
            rel_type,
            source={"id": source, "type": source_type},
            target={"id": target, "type": target_type},
        )
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    if with_git:
        def git(*args: str) -> None:
            subprocess.run(
                ["git", "-C", str(root), "-c", "user.email=fix@example.com", "-c", "user.name=FIX", *args],
                check=True,
                capture_output=True,
            )

        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "FIX synthetic foundation")
    return root
