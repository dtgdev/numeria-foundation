"""Golden-path acceptance scenario for v0.23.0 "Multi-Package
Publishing" (spec section 10):

1. Create a temporary project containing approved Character, Concept,
   and Lesson objects.
2. Declare packages named `canon`, `educator-kit`, and `tutor-runtime`.
3. Run the equivalent of `forge compile`.
4. Verify isolated package directories and expected file formats.
5. Verify one unified report with successful package results and
   artifact checksums.
6. Run compile again from a clean output root and compare checksums.
7. Verify Canon source files did not change.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import yaml

from numeria_forge.compiler.foundation_compiler import FoundationCompiler


def _write_entity(path: Path, **fields: object) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


def _build_fixture(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "numeria.yaml").write_text(
        """
schema_version: "1.0"

foundation:
  id: golden-path-fixture
  name: Golden Path Fixture
  version: "0.1.0"

knowledge_root: knowledge
package_workspaces: []

publishing:
  output_root: build/packages
  packages:
    canon:
      version: "1.0.0"
      output: canon
      selectors:
        include:
          types: [character, concept]
      publishers:
        - type: yaml
        - type: markdown
    educator-kit:
      version: "1.0.0"
      output: educator-kit
      selectors:
        include:
          types: [lesson]
      publishers:
        - type: markdown
    tutor-runtime:
      version: "1.0.0"
      output: tutor-runtime
      selectors:
        include:
          types: [character, concept, lesson]
      publishers:
        - type: json-index
""".strip(),
        encoding="utf-8",
    )

    knowledge_root = root / "knowledge"

    # Directory names follow Canon Law #1 (<canonical-id>-<slug>), and
    # every field the default validator set requires is present, the
    # same way tests/integration/test_compiler_determinism.py's
    # `build_fixture` documents field-by-field -- this fixture exists
    # to exercise Multi-Package Publishing, not to re-litigate Canon
    # validation, so it satisfies those rules rather than working
    # around them.
    _write_entity(
        knowledge_root / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001", type="Character", status="CANON", version="1.0.0",
        name="Derivative", slug="derivative", role="Detective of Change",
        artwork_prompt="A figure made of shifting light.",
    )
    _write_entity(
        knowledge_root / "concepts" / "NUM-CON-000001-limit",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name="Limit", slug="limit",
    )
    _write_entity(
        knowledge_root / "objectives" / "NUM-LO-000001",
        id="NUM-LO-000001", type="LearningObjective", status="CANON", version="1.0.0",
        name="Understand Limits", objective="Explain what a limit is.",
        grade_band="6-8",
    )
    _write_entity(
        knowledge_root / "scenes" / "NUM-SCN-000001",
        id="NUM-SCN-000001", type="Scene", status="CANON", version="1.0.0",
        name="Opening Scene",
    )
    _write_entity(
        knowledge_root / "lessons" / "NUM-LESSON-000001",
        id="NUM-LESSON-000001", type="Lesson", status="CANON", version="1.0.0",
        name="Intro to Limits", grade_band="6-8",
        primary_concept="limit", primary_learning_objective="understand limits",
        estimated_duration_minutes=45,
    )
    _write_entity(
        knowledge_root / "relationships" / "NUM-REL-000001",
        id="NUM-REL-000001", type="REPRESENTED_BY", status="CANON", version="1.0.0",
        source={"id": "NUM-CON-000001", "type": "Concept"},
        target={"id": "NUM-CHR-000001", "type": "Character"},
    )
    _write_entity(
        knowledge_root / "relationships" / "NUM-REL-000002",
        id="NUM-REL-000002", type="TEACHES_CONCEPT", status="CANON", version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-CON-000001", "type": "Concept"},
    )
    _write_entity(
        knowledge_root / "relationships" / "NUM-REL-000003",
        id="NUM-REL-000003", type="TEACHES_OBJECTIVE", status="CANON", version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-LO-000001", "type": "LearningObjective"},
    )
    _write_entity(
        knowledge_root / "relationships" / "NUM-REL-000004",
        id="NUM-REL-000004", type="USES_SCENE", status="CANON", version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-SCN-000001", "type": "Scene"},
    )

    ontology_dir = knowledge_root / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        """
version: "1.0.0"
status: CANON
relationship_types:
  REPRESENTED_BY:
    source: Concept
    target: Character
  TEACHES_CONCEPT:
    source: Lesson
    target: Concept
  TEACHES_OBJECTIVE:
    source: Lesson
    target: LearningObjective
  USES_SCENE:
    source: Lesson
    target: Scene
""".strip(),
        encoding="utf-8",
    )

    curriculum_dir = knowledge_root / "curriculum"
    curriculum_dir.mkdir(parents=True, exist_ok=True)
    (curriculum_dir / "grade-bands.yaml").write_text(
        'grade_bands:\n  "6-8":\n    ages: "11-14"\n', encoding="utf-8"
    )


def _hash_tree(base: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(base.rglob("*")):
        if path.is_file():
            digest.update(str(path.relative_to(base)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def test_golden_path_three_packages_compile_independently(tmp_path: Path) -> None:
    root = tmp_path / "project"
    _build_fixture(root)

    result = FoundationCompiler().compile(root)

    assert result.success is True

    # Step 4: isolated package directories and expected file formats.
    build_root = root / "build" / "packages"
    assert (build_root / "canon" / "NUM-CHR-000001.yaml").is_file()
    assert (build_root / "canon" / "NUM-CHR-000001.md").is_file()
    assert (build_root / "canon" / "NUM-CON-000001.yaml").is_file()
    assert (build_root / "educator-kit" / "NUM-LESSON-000001.md").is_file()
    assert (build_root / "tutor-runtime" / "index.json").is_file()
    # No cross-contamination between package directories.
    assert not (build_root / "educator-kit" / "NUM-CHR-000001.yaml").exists()

    # Step 5: one unified report, successful package results, checksums.
    report_dict = result.report.to_dict()
    assert report_dict["success"] is True
    package_names = {p["name"] for p in report_dict["packages"]}
    assert package_names == {"canon", "educator-kit", "tutor-runtime"}
    for package in report_dict["packages"]:
        assert package["status"] == "success"
        for artifact in package["artifacts"]:
            assert artifact["checksum"]
            assert artifact["byte_size"] > 0
    assert report_dict["provenance"] is not None
    assert report_dict["provenance"]["compilation_id"]


def test_golden_path_two_clean_compiles_produce_identical_checksums(
    tmp_path: Path,
) -> None:
    root = tmp_path / "project"
    _build_fixture(root)

    def artifact_checksums(result) -> list[tuple[str, str]]:
        return sorted(
            (str(a.path), a.checksum)
            for package in result.context.published_packages
            for a in package.artifacts
        )

    first = FoundationCompiler().compile(root)
    checksums_first = artifact_checksums(first)

    shutil.rmtree(root / "build", ignore_errors=True)
    second = FoundationCompiler().compile(root)
    checksums_second = artifact_checksums(second)

    assert checksums_first == checksums_second
    assert len(checksums_first) > 0


def test_golden_path_canon_source_files_are_unchanged_by_compilation(
    tmp_path: Path,
) -> None:
    root = tmp_path / "project"
    _build_fixture(root)
    knowledge_root = root / "knowledge"

    before = _hash_tree(knowledge_root)
    FoundationCompiler().compile(root)
    after = _hash_tree(knowledge_root)

    assert before == after
