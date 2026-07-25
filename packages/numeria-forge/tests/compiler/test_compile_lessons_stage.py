"""Stage-level tests for CompileLessonsStage (v0.20.0 -- "Lesson
Compiler"). Uses the package-internal template root (importlib.resources,
same as FoundationCompiler._resolve_template_root -- see v0.19.1)
because the lesson templates only exist there, not in the old external
`templates/` directory that some pre-v0.19.1 tests still reference."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

import pytest

from numeria_forge.compiler import CompilerContext
from numeria_forge.diagnostics import Severity
from numeria_forge.compiler.stages import (
    BuildKnowledgeModelStage,
    CompileLessonsStage,
    DependencyGraphStage,
    LoadCanonStage,
)

TEMPLATE_ROOT = Path(str(resources.files("numeria_forge") / "templates"))


def write_entity(path: Path, **fields) -> None:
    path.mkdir(parents=True, exist_ok=True)
    lines = []
    for key, value in fields.items():
        if isinstance(value, dict):
            lines.append(f"{key}:")
            for sub_key, sub_value in value.items():
                lines.append(f"  {sub_key}: {sub_value}")
        else:
            lines.append(f"{key}: {value}")
    (path / "entity.yaml").write_text("\n".join(lines), encoding="utf-8")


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


def _write_minimal_lesson_canon(root: Path) -> None:
    """One Lesson with a Concept and a LearningObjective -- enough to
    resolve successfully, nothing more (no Scene/Activity/Assessment)."""

    write_entity(
        root / "concepts" / "delta",
        id="CON-DELTA", type="Concept", status="CANON", version="1.0.0",
        name="Delta",
    )
    write_entity(
        root / "objectives" / "recognize",
        id="LO-RECOGNIZE", type="LearningObjective", status="CANON",
        version="1.0.0", name="Recognize Change",
    )
    write_entity(
        root / "lessons" / "lesson-1",
        id="LESSON-1", type="Lesson", status="CANON", version="1.0.0",
        name="Noticing Delta", summary="A lesson about noticing change.",
    )
    # write_entity's simple key=value writer can express one level of
    # nesting (see the `dict` branch above), but writing both
    # relationship entities directly is clearer here than fighting
    # that helper for a two-level source/target mapping.
    (root / "relationships" / "lesson-teaches-delta").mkdir(
        parents=True, exist_ok=True
    )
    (root / "relationships" / "lesson-teaches-delta" / "entity.yaml").write_text(
        """
id: REL-001
type: TEACHES_CONCEPT
status: CANON
version: "1.0.0"
source:
  id: LESSON-1
  type: Lesson
target:
  id: CON-DELTA
  type: Concept
""".strip(),
        encoding="utf-8",
    )
    (root / "relationships" / "lesson-teaches-objective").mkdir(
        parents=True, exist_ok=True
    )
    (root / "relationships" / "lesson-teaches-objective" / "entity.yaml").write_text(
        """
id: REL-002
type: TEACHES_OBJECTIVE
status: CANON
version: "1.0.0"
source:
  id: LESSON-1
  type: Lesson
target:
  id: LO-RECOGNIZE
  type: LearningObjective
""".strip(),
        encoding="utf-8",
    )
    _write_ontology(root)


def _write_orphan_lesson_canon(root: Path) -> None:
    """A single Lesson with no relationships at all."""

    write_entity(
        root / "lessons" / "orphan",
        id="LESSON-ORPHAN", type="Lesson", status="CANON", version="1.0.0",
        name="Orphan Lesson",
    )
    _write_ontology(root)


def test_requires_loaded_canon(tmp_path: Path) -> None:
    context = CompilerContext(project_root=tmp_path)

    with pytest.raises(RuntimeError):
        CompileLessonsStage(TEMPLATE_ROOT).execute(context)


def test_requires_knowledge_model(tmp_path: Path) -> None:
    _write_orphan_lesson_canon(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)

    with pytest.raises(RuntimeError):
        CompileLessonsStage(TEMPLATE_ROOT).execute(context)


def test_valid_lesson_publishes_exactly_three_artifacts(tmp_path: Path) -> None:
    _write_minimal_lesson_canon(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    CompileLessonsStage(TEMPLATE_ROOT).execute(context)

    assert len(context.generated_assets) == 3
    names = {a.destination.name for a in context.generated_assets}
    assert names == {"lesson.md", "teacher-guide.md", "metadata.yaml"}
    assert all(
        a.destination.parts[:2] == ("lessons", "lesson")
        for a in context.generated_assets
    )
    # The fixture has no Scene, which is WARNING-severity (not an
    # ERROR) -- publishing still succeeds, but the diagnostic is still
    # recorded, matching resolve_lesson's "warn, don't block" contract
    # for optional story context.
    assert len(context.diagnostics) == 1
    assert context.diagnostics[0].severity is Severity.WARNING


def test_valid_lesson_content_includes_concept_and_objective(
    tmp_path: Path,
) -> None:
    _write_minimal_lesson_canon(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    CompileLessonsStage(TEMPLATE_ROOT).execute(context)

    lesson_md = next(
        a for a in context.generated_assets if a.destination.name == "lesson.md"
    )
    assert "Delta" in lesson_md.content
    assert "Recognize Change" in lesson_md.content


def test_orphan_lesson_is_skipped_but_diagnostics_are_recorded(
    tmp_path: Path,
) -> None:
    _write_orphan_lesson_canon(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    CompileLessonsStage(TEMPLATE_ROOT).execute(context)

    assert context.generated_assets == []
    assert len(context.diagnostics) >= 2
    assert all(d.code == "canon.lessons.orphan" for d in context.diagnostics)


def test_no_lessons_in_canon_publishes_nothing(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "concepts" / "delta",
        id="CON-DELTA", type="Concept", status="CANON", version="1.0.0",
        name="Delta",
    )
    _write_ontology(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    CompileLessonsStage(TEMPLATE_ROOT).execute(context)

    assert context.generated_assets == []
    assert context.diagnostics == []


# v0.42.0 -- "Stage Metrics".


def test_reports_considered_rendered_and_bytes_written(tmp_path: Path) -> None:
    _write_minimal_lesson_canon(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    CompileLessonsStage(TEMPLATE_ROOT).execute(context)

    metrics = context.last_stage_metrics
    assert metrics["entities_considered"] == 1
    assert metrics["entities_rendered"] == 1
    assert metrics["entities_reused"] == 0
    assert metrics["entities_invalid"] == 0
    assert metrics["bytes_written"] > 0


def test_reports_invalid_count_for_an_orphan_lesson(tmp_path: Path) -> None:
    _write_orphan_lesson_canon(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    CompileLessonsStage(TEMPLATE_ROOT).execute(context)

    metrics = context.last_stage_metrics
    assert metrics["entities_considered"] == 1
    assert metrics["entities_rendered"] == 0
    assert metrics["entities_invalid"] == 1
    assert metrics["bytes_written"] == 0


def test_reports_reused_count_when_incremental_filtering_skips_a_lesson(
    tmp_path: Path,
) -> None:
    _write_minimal_lesson_canon(tmp_path)
    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)
    DependencyGraphStage().execute(context)
    BuildKnowledgeModelStage().execute(context)
    context.incremental_affected_entity_ids = frozenset({"NOT-THIS-LESSON"})
    CompileLessonsStage(TEMPLATE_ROOT).execute(context)

    metrics = context.last_stage_metrics
    assert metrics["entities_considered"] == 1
    assert metrics["entities_rendered"] == 0
    assert metrics["entities_reused"] == 1
    assert metrics["bytes_written"] == 0
