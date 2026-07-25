"""Stage-level tests for CompileCurriculumStage (v0.22.0 -- "Curriculum
Compiler, scoped core")."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from numeria_forge.compiler import CompilerContext
from numeria_forge.compiler.stages import (
    BuildKnowledgeModelStage,
    CompileCurriculumStage,
    DependencyGraphStage,
    LoadCanonStage,
    TopologicalOrderStage,
)
from numeria_forge.diagnostics import Severity


def write_entity(path: Path, **fields) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


def write_relationship(path: Path, *, rel_id, rel_type, source_id, source_type, target_id, target_type) -> None:
    write_entity(
        path, id=rel_id, type=rel_type, status="CANON", version="1.0.0",
        source={"id": source_id, "type": source_type},
        target={"id": target_id, "type": target_type},
    )


def _write_ontology(root: Path) -> None:
    ontology_dir = root / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        """
version: "1.0.0"
status: CANON

relationship_types:
  TEACHES_CONCEPT:
    source: Lesson
    target: Concept
  TEACHES_OBJECTIVE:
    source: Lesson
    target: LearningObjective
""".strip(),
        encoding="utf-8",
    )


def _write_grade_bands(root: Path) -> None:
    curriculum_dir = root / "curriculum"
    curriculum_dir.mkdir(parents=True, exist_ok=True)
    (curriculum_dir / "grade-bands.yaml").write_text(
        'grade_bands:\n  Early:\n    ages: "5-7"\n', encoding="utf-8"
    )


def _write_one_lesson_canon(root: Path) -> None:
    write_entity(
        root / "concepts" / "delta", id="CON-DELTA", type="Concept",
        status="CANON", version="1.0.0", name="Delta",
    )
    write_entity(
        root / "objectives" / "recognize", id="LO-RECOGNIZE",
        type="LearningObjective", status="CANON", version="1.0.0",
        name="Recognize Change",
    )
    write_entity(
        root / "lessons" / "lesson-1", id="LESSON-1", type="Lesson",
        status="CANON", version="1.0.0", name="Noticing Delta",
        grade_band="Early", estimated_duration_minutes=20,
    )
    write_relationship(
        root / "relationships" / "teaches-concept", rel_id="REL-001",
        rel_type="TEACHES_CONCEPT", source_id="LESSON-1", source_type="Lesson",
        target_id="CON-DELTA", target_type="Concept",
    )
    write_relationship(
        root / "relationships" / "teaches-objective", rel_id="REL-002",
        rel_type="TEACHES_OBJECTIVE", source_id="LESSON-1", source_type="Lesson",
        target_id="LO-RECOGNIZE", target_type="LearningObjective",
    )
    _write_ontology(root)
    _write_grade_bands(root)


def _run_pipeline(root: Path) -> CompilerContext:
    context = CompilerContext(project_root=root)
    LoadCanonStage(knowledge_root=root).execute(context)
    DependencyGraphStage().execute(context)
    TopologicalOrderStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    CompileCurriculumStage().execute(context)
    return context


def test_requires_loaded_canon(tmp_path: Path) -> None:
    context = CompilerContext(project_root=tmp_path)

    with pytest.raises(RuntimeError):
        CompileCurriculumStage().execute(context)


def test_requires_knowledge_model(tmp_path: Path) -> None:
    _write_one_lesson_canon(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)

    with pytest.raises(RuntimeError):
        CompileCurriculumStage().execute(context)


def test_one_lesson_band_publishes_two_artifacts(tmp_path: Path) -> None:
    _write_one_lesson_canon(tmp_path)
    context = _run_pipeline(tmp_path)

    assert len(context.generated_assets) == 2
    destinations = {a.destination for a in context.generated_assets}
    assert Path("curriculum/early/curriculum-plan.md") in destinations
    assert Path("curriculum/early/curriculum-plan.yaml") in destinations
    # The fixture Lesson has no Scene -- resolve_lesson (reused inside
    # CurriculumPlanner) always flags that as a WARNING ("no story
    # context"), same as CompileLessonsStage's analogous fixture.
    # WARNING-only, so the band still publishes.
    assert len(context.diagnostics) == 1
    assert context.diagnostics[0].severity is Severity.WARNING


def test_plan_markdown_mentions_the_lesson(tmp_path: Path) -> None:
    _write_one_lesson_canon(tmp_path)
    context = _run_pipeline(tmp_path)

    plan_md = next(
        a for a in context.generated_assets if a.destination.name == "curriculum-plan.md"
    )
    assert "LESSON-1" in plan_md.content
    assert "Noticing Delta" in plan_md.content


def test_no_lessons_in_canon_publishes_nothing(tmp_path: Path) -> None:
    _write_ontology(tmp_path)
    _write_grade_bands(tmp_path)
    context = _run_pipeline(tmp_path)

    assert context.generated_assets == []
    assert context.diagnostics == []


def test_two_grade_bands_publish_two_plans(tmp_path: Path) -> None:
    _write_one_lesson_canon(tmp_path)
    write_entity(
        tmp_path / "concepts" / "epsilon", id="CON-EPSILON", type="Concept",
        status="CANON", version="1.0.0", name="Epsilon",
    )
    write_entity(
        tmp_path / "objectives" / "explore", id="LO-EXPLORE",
        type="LearningObjective", status="CANON", version="1.0.0",
        name="Explore",
    )
    write_entity(
        tmp_path / "lessons" / "lesson-2", id="LESSON-2", type="Lesson",
        status="CANON", version="1.0.0", name="Exploring Epsilon",
        grade_band="Explorer", estimated_duration_minutes=30,
    )
    write_relationship(
        tmp_path / "relationships" / "teaches-concept-2", rel_id="REL-003",
        rel_type="TEACHES_CONCEPT", source_id="LESSON-2", source_type="Lesson",
        target_id="CON-EPSILON", target_type="Concept",
    )
    write_relationship(
        tmp_path / "relationships" / "teaches-objective-2", rel_id="REL-004",
        rel_type="TEACHES_OBJECTIVE", source_id="LESSON-2", source_type="Lesson",
        target_id="LO-EXPLORE", target_type="LearningObjective",
    )
    # "Explorer" isn't in grade-bands.yaml for this fixture -- the
    # catalog is advisory, so Forge still plans and publishes it, just
    # with a WARNING attached (see CurriculumPlanner's module
    # docstring).
    context = _run_pipeline(tmp_path)

    destinations = {a.destination for a in context.generated_assets}
    assert Path("curriculum/early/curriculum-plan.md") in destinations
    assert Path("curriculum/explorer/curriculum-plan.md") in destinations
    assert any(d.code == "curriculum.unknown-grade-band" for d in context.diagnostics)


def test_a_lesson_missing_its_concept_skips_only_its_band(tmp_path: Path) -> None:
    # LESSON-ORPHAN has no TEACHES_CONCEPT/TEACHES_OBJECTIVE -- an
    # ERROR from resolve_lesson, which is the one thing that still
    # skips a band's publication entirely ("no orphan curricula
    # allowed"). A perfectly valid band (Early) still publishes.
    _write_one_lesson_canon(tmp_path)
    write_entity(
        tmp_path / "lessons" / "lesson-orphan", id="LESSON-ORPHAN",
        type="Lesson", status="CANON", version="1.0.0",
        name="Orphan Lesson", grade_band="Broken",
    )
    context = _run_pipeline(tmp_path)

    destinations = {a.destination for a in context.generated_assets}
    assert Path("curriculum/early/curriculum-plan.md") in destinations
    assert not any(d.parent.name == "broken" for d in destinations)
    assert any(d.code == "canon.lessons.orphan" for d in context.diagnostics)


# v0.42.0 -- "Stage Metrics".


def test_reports_bands_considered_regenerated_and_bytes_written(
    tmp_path: Path,
) -> None:
    _write_one_lesson_canon(tmp_path)
    context = _run_pipeline(tmp_path)

    metrics = context.last_stage_metrics
    assert metrics["bands_considered"] == 1
    assert metrics["bands_regenerated"] == 1
    assert metrics["bands_reused"] == 0
    assert metrics["bands_invalid"] == 0
    assert metrics["bytes_written"] > 0


def test_reports_invalid_count_for_a_band_with_an_orphan_lesson(
    tmp_path: Path,
) -> None:
    write_entity(
        tmp_path / "lessons" / "lesson-orphan", id="LESSON-ORPHAN",
        type="Lesson", status="CANON", version="1.0.0",
        name="Orphan Lesson", grade_band="Broken",
    )
    _write_ontology(tmp_path)
    _write_grade_bands(tmp_path)
    context = _run_pipeline(tmp_path)

    metrics = context.last_stage_metrics
    assert metrics["bands_considered"] == 1
    assert metrics["bands_regenerated"] == 0
    assert metrics["bands_invalid"] == 1


def test_reports_reused_count_when_no_lesson_in_the_band_is_affected(
    tmp_path: Path,
) -> None:
    _write_one_lesson_canon(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    TopologicalOrderStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    context.incremental_affected_entity_ids = frozenset({"SOME-OTHER-LESSON"})
    CompileCurriculumStage().execute(context)

    metrics = context.last_stage_metrics
    assert metrics["bands_considered"] == 1
    assert metrics["bands_regenerated"] == 0
    assert metrics["bands_reused"] == 1
