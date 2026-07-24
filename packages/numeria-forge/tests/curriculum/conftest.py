"""Fixture Canon for the Curriculum Compiler (v0.22.0, scoped core) tests.

Two grade bands' worth of content:

* Early: CON-A (no prerequisites) and CON-B (REQUIRES CON-A and
  CON-C). LESSON-A teaches CON-A (100 min). LESSON-B teaches CON-B
  (100 min). CON-C has no Lesson anywhere in the Canon -- exercises
  the "unfilled prerequisite" diagnostic. LESSON-NO-DURATION teaches
  CON-D and has no `estimated_duration_minutes` -- exercises the
  pacing "missing duration" diagnostic.
* Explorer: LESSON-EXPLORER teaches CON-E -- exists purely so
  `CompileCurriculumStage`'s multi-grade-band discovery has two bands
  to discover, not one.

`curriculum/grade-bands.yaml` declares Early and Explorer (plus a
third, Scholar, with no Lessons at all -- for testing an empty-band
plan).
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


def _write_lesson_teaching(
    root: Path,
    *,
    lesson_id: str,
    concept_id: str,
    grade_band: str,
    duration_minutes: int | None,
    rel_prefix: str,
) -> None:
    fields = dict(
        id=lesson_id, type="Lesson", status="CANON", version="1.0.0",
        name=lesson_id.title().replace("-", " "), grade_band=grade_band,
    )
    if duration_minutes is not None:
        fields["estimated_duration_minutes"] = duration_minutes

    _write_entity(root / "lessons" / lesson_id.lower(), **fields)

    _write_entity(
        root / "objectives" / f"{lesson_id.lower()}-objective",
        id=f"LO-{lesson_id}", type="LearningObjective", status="CANON",
        version="1.0.0", name=f"{lesson_id} objective",
    )

    _write_relationship(
        root / "relationships" / f"{rel_prefix}-teaches-concept",
        rel_id=f"REL-{rel_prefix}-TC", rel_type="TEACHES_CONCEPT",
        source_id=lesson_id, source_type="Lesson",
        target_id=concept_id, target_type="Concept",
    )
    _write_relationship(
        root / "relationships" / f"{rel_prefix}-teaches-objective",
        rel_id=f"REL-{rel_prefix}-TO", rel_type="TEACHES_OBJECTIVE",
        source_id=lesson_id, source_type="Lesson",
        target_id=f"LO-{lesson_id}", target_type="LearningObjective",
    )


def knowledge_root(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge"

    for concept_id in ("CON-A", "CON-B", "CON-C", "CON-D", "CON-E"):
        _write_entity(
            root / "concepts" / concept_id.lower(),
            id=concept_id, type="Concept", status="CANON", version="1.0.0",
            name=concept_id,
        )

    _write_relationship(
        root / "relationships" / "b-requires-a",
        rel_id="REL-REQ-1", rel_type="REQUIRES",
        source_id="CON-B", source_type="Concept",
        target_id="CON-A", target_type="Concept",
    )
    _write_relationship(
        root / "relationships" / "b-requires-c",
        rel_id="REL-REQ-2", rel_type="REQUIRES",
        source_id="CON-B", source_type="Concept",
        target_id="CON-C", target_type="Concept",
    )

    _write_lesson_teaching(
        root, lesson_id="LESSON-A", concept_id="CON-A", grade_band="Early",
        duration_minutes=100, rel_prefix="la",
    )
    _write_lesson_teaching(
        root, lesson_id="LESSON-B", concept_id="CON-B", grade_band="Early",
        duration_minutes=100, rel_prefix="lb",
    )
    _write_lesson_teaching(
        root, lesson_id="LESSON-NO-DURATION", concept_id="CON-D",
        grade_band="Early", duration_minutes=None, rel_prefix="lnd",
    )
    _write_lesson_teaching(
        root, lesson_id="LESSON-EXPLORER", concept_id="CON-E",
        grade_band="Explorer", duration_minutes=30, rel_prefix="le",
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
""".strip(),
        encoding="utf-8",
    )

    curriculum_dir = root / "curriculum"
    curriculum_dir.mkdir(parents=True, exist_ok=True)
    (curriculum_dir / "grade-bands.yaml").write_text(
        """
grade_bands:
  Early:
    ages: "5-7"
  Explorer:
    ages: "7-9"
  Scholar:
    ages: "13-15"
""".strip(),
        encoding="utf-8",
    )

    return root


@pytest.fixture
def model(tmp_path: Path) -> CanonicalKnowledgeModel:
    return CanonicalKnowledgeModel.build_from_root(knowledge_root(tmp_path))
