from pathlib import Path

import yaml

from numeria_forge.compiler import FoundationCompiler
from numeria_forge.compiler.context import CompilerContext
from numeria_forge.compiler.stage import CompilerStage


def write_entity(path: Path, **fields) -> None:
    path.mkdir(parents=True, exist_ok=True)
    lines = [f"{key}: {value}" for key, value in fields.items()]
    (path / "entity.yaml").write_text("\n".join(lines), encoding="utf-8")


def write_numeria_yaml(root: Path, workspaces: list[str]) -> None:
    workspace_lines = "\n".join(f"  - {w}" for w in workspaces)
    (root / "numeria.yaml").write_text(
        f"""
schema_version: "1.0"

foundation:
  id: test-foundation
  name: Test Foundation
  version: "0.1.0"

knowledge_root: knowledge

package_workspaces:
{workspace_lines}
""".strip(),
        encoding="utf-8",
    )


def test_foundation_compile_fails_on_invalid_canon(tmp_path: Path) -> None:
    write_numeria_yaml(tmp_path, ["packages/example"])

    write_entity(
        tmp_path / "knowledge" / "characters" / "wrong-dir",
        id="NUM-CHR-000001",
        type="Character",
        status="draft",
        version="1.0.0",
        name="Derivative",
    )

    result = FoundationCompiler().compile(tmp_path)

    assert result.success is False
    assert len(result.report.diagnostics) > 0
    assert result.package_results == ()


def test_foundation_compile_generates_packages_when_canon_is_clean(
    tmp_path: Path,
) -> None:
    write_numeria_yaml(tmp_path, ["packages/example"])

    write_entity(
        tmp_path / "knowledge" / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        role="Detective",
    )

    ontology_dir = tmp_path / "knowledge" / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        "version: 1.0.0\nstatus: CANON\nrelationship_types: {}\n",
        encoding="utf-8",
    )

    package_directory = tmp_path / "packages" / "example" / "derivative"
    package_directory.mkdir(parents=True)
    (package_directory / "manifest.yaml").write_text(
        """
schema_version: "1.0"

entity:
  type: concept
  id: numeria:concept:derivative
  slug: derivative
  title: Derivative

outputs:
  - artifact: readme
""".strip(),
        encoding="utf-8",
    )

    template_root = (
        Path(__file__).resolve().parents[2] / "templates"
    )

    result = FoundationCompiler(template_root=template_root).compile(tmp_path)

    assert result.success is True
    assert len(result.package_results) == 1
    assert result.artifact_count == 1


def test_foundation_compile_fails_on_a_dependency_cycle(tmp_path: Path) -> None:
    write_numeria_yaml(tmp_path, ["packages/example"])

    for entity_id, name in (
        ("NUM-CON-000001", "Limit"),
        ("NUM-CON-000002", "Derivative"),
    ):
        write_entity(
            tmp_path / "knowledge" / "concepts" / f"{entity_id}-{name.lower()}",
            id=entity_id,
            type="Concept",
            status="CANON",
            version="1.0.0",
            name=name,
        )

    # A REQUIRES cycle: Derivative requires Limit requires Derivative.
    for edge_id, source_id, target_id in (
        ("NUM-REL-000001", "NUM-CON-000002", "NUM-CON-000001"),
        ("NUM-REL-000002", "NUM-CON-000001", "NUM-CON-000002"),
    ):
        relationship_dir = tmp_path / "knowledge" / "relationships" / edge_id
        relationship_dir.mkdir(parents=True, exist_ok=True)
        (relationship_dir / "entity.yaml").write_text(
            yaml.safe_dump(
                {
                    "id": edge_id,
                    "type": "REQUIRES",
                    "status": "CANON",
                    "version": "1.0.0",
                    "source": {"id": source_id, "type": "Concept"},
                    "target": {"id": target_id, "type": "Concept"},
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )

    ontology_dir = tmp_path / "knowledge" / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        "version: 1.0.0\nstatus: CANON\nrelationship_types:\n"
        "  REQUIRES:\n    source: Concept\n    target: Concept\n"
        "    acyclic: true\n",
        encoding="utf-8",
    )

    result = FoundationCompiler().compile(tmp_path)

    assert result.success is False
    assert result.package_results == ()
    codes = {d.code for d in result.report.diagnostics}
    assert "canon.semantics.dependency-cycle" in codes


def test_foundation_compile_generates_and_publishes_canon_content(
    tmp_path: Path,
) -> None:
    """End-to-end: real Canon entities (no manifest.yaml at all) produce
    build/ output, routed by type, plus build/reports/*."""

    write_numeria_yaml(tmp_path, ["packages/none"])

    write_entity(
        tmp_path / "knowledge" / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        slug="derivative",
        role="Detective",
    )
    write_entity(
        tmp_path / "knowledge" / "lessons" / "NUM-LESSON-000001",
        id="NUM-LESSON-000001",
        type="Lesson",
        status="CANON",
        version="1.0.0",
        name="Intro to Derivatives",
        grade_band="6-8",
        primary_concept="derivative",
        primary_learning_objective="understand rate of change",
    )
    write_entity(
        tmp_path / "knowledge" / "objectives" / "NUM-LO-000001",
        id="NUM-LO-000001",
        type="LearningObjective",
        status="CANON",
        version="1.0.0",
        name="Understand Rate of Change",
        objective="Explain how a derivative measures rate of change.",
        grade_band="6-8",
    )
    write_entity(
        tmp_path / "knowledge" / "concepts" / "NUM-CON-000001",
        id="NUM-CON-000001",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Derivative",
    )

    ontology_dir = tmp_path / "knowledge" / "ontology"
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

    write_entity(
        tmp_path / "knowledge" / "relationships" / "NUM-REL-000001",
        id="NUM-REL-000001",
        type="TEACHES_CONCEPT",
        status="CANON",
        version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-CON-000001", "type": "Concept"},
    )
    write_entity(
        tmp_path / "knowledge" / "relationships" / "NUM-REL-000002",
        id="NUM-REL-000002",
        type="TEACHES_OBJECTIVE",
        status="CANON",
        version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-LO-000001", "type": "LearningObjective"},
    )

    result = FoundationCompiler().compile(tmp_path)

    assert result.success is True

    # knowledge_model is a first-class artifact of the result, not
    # something callers should have to dig out of .context (v0.16.0).
    assert result.knowledge_model is not None
    assert result.knowledge_model is result.context.knowledge_model
    assert result.knowledge_model.query.get("NUM-CHR-000001") is not None

    build_directory = tmp_path / "build"

    character_readme = (
        build_directory
        / "canon"
        / "character"
        / "NUM-CHR-000001-derivative"
        / "README.md"
    )
    character_card = (
        build_directory
        / "canon"
        / "character"
        / "NUM-CHR-000001-derivative"
        / "CHARACTER_CARD.md"
    )
    lesson_readme = (
        build_directory / "lessons" / "lesson" / "NUM-LESSON-000001" / "README.md"
    )
    lesson_body = (
        build_directory / "lessons" / "lesson" / "NUM-LESSON-000001" / "lesson.md"
    )
    teacher_guide = (
        build_directory
        / "lessons"
        / "lesson"
        / "NUM-LESSON-000001"
        / "teacher-guide.md"
    )
    lesson_metadata = (
        build_directory / "lessons" / "lesson" / "NUM-LESSON-000001" / "metadata.yaml"
    )

    assert character_readme.exists()
    assert character_card.exists()
    assert lesson_readme.exists()
    assert lesson_body.exists()
    assert teacher_guide.exists()
    assert lesson_metadata.exists()
    assert "Derivative" in character_readme.read_text(encoding="utf-8")

    reports_directory = build_directory / "reports"
    assert (reports_directory / "compile.json").exists()
    assert (reports_directory / "diagnostics.json").exists()
    assert (reports_directory / "diagnostics.md").exists()

    import json

    compile_data = json.loads(
        (reports_directory / "compile.json").read_text(encoding="utf-8")
    )
    assert compile_data["success"] is True
    # 2 Character (readme + character_card) + 1 Lesson README + 1
    # LearningObjective README + 1 Concept README (all from
    # GenerateMissingAssetsStage), plus 7 from CompileLessonsStage
    # (lesson.md, teacher-guide.md, metadata.yaml from v0.20.0, plus
    # worksheet.md, practice-questions.md, challenge-problems.md,
    # discussion-prompts.md added in v0.43.0 -- "Lesson Content
    # Generation"), plus 2 from CompileCurriculumStage
    # (curriculum-plan.md, curriculum-plan.yaml -- v0.22.0; this
    # fixture's Lesson is tagged grade_band: "6-8", which isn't
    # declared in any knowledge/curriculum/grade-bands.yaml here --
    # advisory only, so it still plans and publishes, see
    # CURRICULUM_COMPILER.md). 5 + 7 + 2 = 14.
    assert compile_data["generated_assets"] == 14



class _RecordingStage(CompilerStage):
    """A minimal custom CompilerStage, standing in for a caller-supplied
    extension -- proves `extra_stages` (v0.19.0 -- "Compiler Hardening")
    actually runs, with access to everything the built-in pipeline has
    already populated on the context by that point."""

    def __init__(self, calls: list[str]) -> None:
        self._calls = calls

    @property
    def name(self) -> str:
        return "test.recording-stage"

    def execute(self, context: CompilerContext) -> None:
        self._calls.append(self.name)
        # Prove this runs *after* the knowledge graph has been built --
        # extra_stages are wired in right after PublishKnowledgeGraphStage.
        assert context.knowledge_model is not None


def test_extra_stages_run_and_are_counted(tmp_path: Path) -> None:
    write_numeria_yaml(tmp_path, ["packages/example"])

    write_entity(
        tmp_path / "knowledge" / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        role="Detective",
    )

    ontology_dir = tmp_path / "knowledge" / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        "version: 1.0.0\nstatus: CANON\nrelationship_types: {}\n",
        encoding="utf-8",
    )

    package_directory = tmp_path / "packages" / "example" / "derivative"
    package_directory.mkdir(parents=True)
    (package_directory / "manifest.yaml").write_text(
        """
schema_version: "1.0"

entity:
  type: concept
  id: numeria:concept:derivative
  slug: derivative
  title: Derivative

outputs:
  - artifact: readme
""".strip(),
        encoding="utf-8",
    )

    template_root = Path(__file__).resolve().parents[2] / "templates"

    calls: list[str] = []
    without_extra = FoundationCompiler(template_root=template_root).compile(tmp_path)
    with_extra = FoundationCompiler(
        template_root=template_root,
        extra_stages=(_RecordingStage(calls),),
    ).compile(tmp_path)

    assert with_extra.success is True
    assert calls == ["test.recording-stage"]
    # Exactly one more stage ran than the identical compile without
    # extra_stages -- proves the extension point adds work without
    # changing anything else about the pipeline.
    assert (
        with_extra.report.stages_executed
        == without_extra.report.stages_executed + 1
    )


def test_no_extra_stages_by_default(tmp_path: Path) -> None:
    write_numeria_yaml(tmp_path, ["packages/example"])

    write_entity(
        tmp_path / "knowledge" / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        role="Detective",
    )

    ontology_dir = tmp_path / "knowledge" / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        "version: 1.0.0\nstatus: CANON\nrelationship_types: {}\n",
        encoding="utf-8",
    )

    template_root = Path(__file__).resolve().parents[2] / "templates"

    result = FoundationCompiler(template_root=template_root).compile(tmp_path)

    assert result.success is True
    assert result.report.duration_seconds is not None
    assert result.report.duration_seconds >= 0


def test_compile_works_standalone_with_no_template_root_override(
    tmp_path: Path,
) -> None:
    """v0.20.0 regression test for a real bug: FoundationCompiler's
    default template_root used to be `foundation_root / "packages" /
    "numeria-forge" / "templates"`, which only ever existed for this
    one monorepo checkout. Any standalone project created by `forge
    init` elsewhere -- exactly what `tmp_path` simulates here -- hit
    an unhandled TemplateNotFound the moment it had a real, valid
    entity to render output for. Templates now ship inside the
    installed package and are located via importlib.resources, so
    this must succeed with *zero* template_root override, from a
    project that shares nothing with this repo's layout."""

    write_numeria_yaml(tmp_path, ["packages/none"])

    write_entity(
        tmp_path / "knowledge" / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        slug="derivative",
        role="Detective",
    )

    ontology_dir = tmp_path / "knowledge" / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        "version: 1.0.0\nstatus: CANON\nrelationship_types: {}\n",
        encoding="utf-8",
    )

    # No template_root= at all -- this is the exact call
    # `forge compile` makes.
    result = FoundationCompiler().compile(tmp_path)

    assert result.success is True

    readme = (
        tmp_path
        / "build"
        / "canon"
        / "character"
        / "NUM-CHR-000001-derivative"
        / "README.md"
    )
    assert readme.is_file()
    assert "Derivative" in readme.read_text(encoding="utf-8")


# v0.41.0 -- "Compiler Profiling": FoundationCompiler(profile=True).


def _minimal_foundation(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    write_numeria_yaml(root, ["packages/example"])
    write_entity(
        root / "knowledge" / "concepts" / "NUM-CON-000001-derivative",
        id="NUM-CON-000001",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Derivative",
    )

    ontology_dir = root / "knowledge" / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        "version: 1.0.0\nstatus: CANON\nrelationship_types: {}\n",
        encoding="utf-8",
    )

    return root


def test_profile_false_never_writes_a_profile_report(tmp_path: Path) -> None:
    root = _minimal_foundation(tmp_path)

    result = FoundationCompiler().compile(root, profile=False)

    assert result.success is True
    assert not (root / "build" / "reports" / "profile.txt").is_file()


def test_profile_true_writes_a_profile_report(tmp_path: Path) -> None:
    root = _minimal_foundation(tmp_path)

    result = FoundationCompiler().compile(root, profile=True)

    assert result.success is True
    profile_path = root / "build" / "reports" / "profile.txt"
    assert profile_path.is_file()

    content = profile_path.read_text(encoding="utf-8")
    assert "Top 30 functions by cumulative time" in content
    assert "Top 30 functions by own time" in content


def test_profile_true_and_false_produce_the_same_build_output(tmp_path: Path) -> None:
    """The one thing `--profile` must never do: change what gets
    built. Compares every file under `build/` except `reports/` (the
    report itself, and now the profile, both carry run-specific,
    deliberately non-reproducible values -- see
    `tests/integration/test_compiler_determinism.py` for the report
    comparison that does the real determinism check on report
    content)."""

    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    _minimal_foundation(root_a)
    _minimal_foundation(root_b)

    FoundationCompiler().compile(root_a, profile=False)
    FoundationCompiler().compile(root_b, profile=True)

    def _tree(root: Path) -> dict[str, str]:
        build = root / "build"
        return {
            str(p.relative_to(build)): p.read_text(encoding="utf-8")
            for p in sorted(build.rglob("*"))
            if p.is_file() and "reports" not in p.parts
        }

    assert _tree(root_a) == _tree(root_b)
