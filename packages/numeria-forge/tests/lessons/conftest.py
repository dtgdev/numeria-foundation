"""Fixture Canon for the Lesson Compiler (v0.20.0) tests.

A small, self-contained lesson: LESSON-1 teaches CON-DELTA (which
itself REQUIRES CON-PREREQ) and LO-RECOGNIZE, uses SCN-1 (which
features CHR-1 and CHR-2), and is referenced by ACT-1 (PART_OF_LESSON)
and ASMT-1 (EVALUATES_LESSON) -- one of every relationship type
`resolve_lesson` looks for, so a single fixture exercises the whole
resolution path. A second Lesson, LESSON-ORPHAN, has none of these
relationships, for testing the "no orphan lessons allowed" diagnostics.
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


def knowledge_root(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge"

    _write_entity(
        root / "concepts" / "delta",
        id="CON-DELTA", type="Concept", status="CANON", version="1.0.0",
        name="Delta", summary="The difference between two values.",
    )
    _write_entity(
        root / "concepts" / "prereq",
        id="CON-PREREQ", type="Concept", status="CANON", version="1.0.0",
        name="Prerequisite Concept",
    )
    _write_entity(
        root / "objectives" / "recognize",
        id="LO-RECOGNIZE", type="LearningObjective", status="CANON", version="1.0.0",
        name="Recognize Change",
    )
    _write_entity(
        root / "scenes" / "scn-1",
        id="SCN-1", type="Scene", status="CANON", version="1.0.0",
        name="The First Scene",
    )
    _write_entity(
        root / "characters" / "chr-1",
        id="CHR-1", type="Character", status="CANON", version="1.0.0",
        name="Hero One",
    )
    _write_entity(
        root / "characters" / "chr-2",
        id="CHR-2", type="Character", status="CANON", version="1.0.0",
        name="Hero Two",
    )
    _write_entity(
        root / "activities" / "act-1",
        id="ACT-1", type="Activity", status="CANON", version="1.0.0",
        name="Spot the Difference",
    )
    _write_entity(
        root / "assessments" / "asmt-1",
        id="ASMT-1", type="Assessment", status="CANON", version="1.0.0",
        name="Delta Check",
    )
    _write_entity(
        root / "lessons" / "lesson-1",
        id="LESSON-1", type="Lesson", status="CANON", version="1.0.0",
        name="Noticing Delta",
        summary="A lesson about noticing change.",
        grade_band="Early",
        estimated_duration_minutes=15,
    )
    _write_entity(
        root / "lessons" / "lesson-orphan",
        id="LESSON-ORPHAN", type="Lesson", status="CANON", version="1.0.0",
        name="Orphan Lesson",
    )

    _write_relationship(
        root / "relationships" / "delta-requires-prereq",
        rel_id="REL-001", rel_type="REQUIRES",
        source_id="CON-DELTA", source_type="Concept",
        target_id="CON-PREREQ", target_type="Concept",
    )
    _write_relationship(
        root / "relationships" / "lesson-teaches-delta",
        rel_id="REL-002", rel_type="TEACHES_CONCEPT",
        source_id="LESSON-1", source_type="Lesson",
        target_id="CON-DELTA", target_type="Concept",
    )
    _write_relationship(
        root / "relationships" / "lesson-teaches-objective",
        rel_id="REL-003", rel_type="TEACHES_OBJECTIVE",
        source_id="LESSON-1", source_type="Lesson",
        target_id="LO-RECOGNIZE", target_type="LearningObjective",
    )
    _write_relationship(
        root / "relationships" / "lesson-uses-scene",
        rel_id="REL-004", rel_type="USES_SCENE",
        source_id="LESSON-1", source_type="Lesson",
        target_id="SCN-1", target_type="Scene",
    )
    _write_relationship(
        root / "relationships" / "scene-features-chr-1",
        rel_id="REL-005", rel_type="FEATURES_CHARACTER",
        source_id="SCN-1", source_type="Scene",
        target_id="CHR-1", target_type="Character",
    )
    _write_relationship(
        root / "relationships" / "scene-features-chr-2",
        rel_id="REL-006", rel_type="FEATURES_CHARACTER",
        source_id="SCN-1", source_type="Scene",
        target_id="CHR-2", target_type="Character",
    )
    _write_relationship(
        root / "relationships" / "activity-part-of-lesson",
        rel_id="REL-007", rel_type="PART_OF_LESSON",
        source_id="ACT-1", source_type="Activity",
        target_id="LESSON-1", target_type="Lesson",
    )
    _write_relationship(
        root / "relationships" / "assessment-evaluates-lesson",
        rel_id="REL-008", rel_type="EVALUATES_LESSON",
        source_id="ASMT-1", source_type="Assessment",
        target_id="LESSON-1", target_type="Lesson",
    )

    ontology_dir = root / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        """
version: "1.0.0"
status: CANON

relationship_types:
  REQUIRES:
    source: Concept
    target: Concept
    acyclic: true
    category: learning
    traversal: learning
  TEACHES_CONCEPT:
    source: Lesson
    target: Concept
  TEACHES_OBJECTIVE:
    source: Lesson
    target: LearningObjective
  USES_SCENE:
    source: Lesson
    target: Scene
  FEATURES_CHARACTER:
    source: Scene
    target: Character
  PART_OF_LESSON:
    source: Activity
    target: Lesson
  EVALUATES_LESSON:
    source: Assessment
    target: Lesson
""".strip(),
        encoding="utf-8",
    )

    return root


@pytest.fixture
def model(tmp_path: Path) -> CanonicalKnowledgeModel:
    return CanonicalKnowledgeModel.build_from_root(knowledge_root(tmp_path))
