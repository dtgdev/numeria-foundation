"""Integration tests for `FoundationCompiler.compile(incremental=True)`
(v0.27.0 -- "Incremental Compilation").

Exercises the real pipeline end to end -- unlike
`tests/compiler/test_incremental.py`, which tests the change-detection
module in isolation, these tests confirm the skip behavior actually
happens (or doesn't) in `build/` across real, successive compiles.
"""

from __future__ import annotations

import time
from pathlib import Path

import yaml

from numeria_forge.compiler import FoundationCompiler
from numeria_forge.compiler.incremental import STATE_FILENAME


def _write_entity(path: Path, **fields: object) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


def _write_numeria_yaml(root: Path) -> None:
    (root / "numeria.yaml").write_text(
        """
schema_version: "1.0"

foundation:
  id: test-foundation
  name: Test Foundation
  version: "0.1.0"

knowledge_root: knowledge

package_workspaces: []
""".strip(),
        encoding="utf-8",
    )


def _write_requires_ontology(root: Path) -> None:
    ontology_dir = root / "knowledge" / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        yaml.safe_dump(
            {
                "version": "1.0.0",
                "status": "CANON",
                "relationship_types": {
                    "REQUIRES": {
                        "source": "Concept",
                        "target": "Concept",
                        "acyclic": True,
                        "category": "learning",
                        "traversal": "learning",
                    },
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )


def _seed_two_concept_chain(root: Path) -> None:
    """NUM-CON-000002 REQUIRES NUM-CON-000001."""

    _write_numeria_yaml(root)

    _write_entity(
        root / "knowledge" / "concepts" / "NUM-CON-000001-a",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name="A",
    )
    _write_entity(
        root / "knowledge" / "concepts" / "NUM-CON-000002-b",
        id="NUM-CON-000002", type="Concept", status="CANON", version="1.0.0",
        name="B",
    )
    _write_entity(
        root / "knowledge" / "relationships" / "NUM-REL-000001",
        id="NUM-REL-000001", type="REQUIRES", status="CANON", version="1.0.0",
        source={"id": "NUM-CON-000002", "type": "Concept"},
        target={"id": "NUM-CON-000001", "type": "Concept"},
    )

    _write_requires_ontology(root)


def _readmes(root: Path) -> dict[str, Path]:
    return {
        p.parent.name: p
        for p in sorted((root / "build" / "canon" / "concept").rglob("README.md"))
    }


def _mtimes(paths: dict[str, Path]) -> dict[str, int]:
    return {name: path.stat().st_mtime_ns for name, path in paths.items()}


def test_first_incremental_compile_generates_everything(tmp_path: Path) -> None:
    _seed_two_concept_chain(tmp_path)

    result = FoundationCompiler().compile(tmp_path, incremental=True)

    assert result.success is True
    assert result.report.incremental is False  # nothing to diff against yet
    assert result.report.generated_assets == 2
    assert (tmp_path / "build" / STATE_FILENAME).is_file()


def test_second_unchanged_incremental_compile_touches_nothing(tmp_path: Path) -> None:
    _seed_two_concept_chain(tmp_path)
    compiler = FoundationCompiler()

    compiler.compile(tmp_path, incremental=True)
    readmes = _readmes(tmp_path)
    before = _mtimes(readmes)

    time.sleep(0.02)
    result = compiler.compile(tmp_path, incremental=True)

    assert result.success is True
    assert result.report.incremental is True
    assert result.report.affected_entity_count == 0
    assert result.report.generated_assets == 0
    assert _mtimes(readmes) == before


def test_changing_one_concept_regenerates_it_and_its_dependent(
    tmp_path: Path,
) -> None:
    _seed_two_concept_chain(tmp_path)
    compiler = FoundationCompiler()

    compiler.compile(tmp_path, incremental=True)
    readmes = _readmes(tmp_path)
    before = _mtimes(readmes)

    _write_entity(
        tmp_path / "knowledge" / "concepts" / "NUM-CON-000001-a",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name="A Renamed",
    )

    time.sleep(0.02)
    result = compiler.compile(tmp_path, incremental=True)

    assert result.success is True
    assert result.report.affected_entity_count == 2  # A itself, B via REQUIRES
    assert result.report.generated_assets == 2
    after = _mtimes(readmes)
    assert after["NUM-CON-000001"] != before["NUM-CON-000001"]
    assert after["NUM-CON-000002"] != before["NUM-CON-000002"]


def test_changing_an_unrelated_concept_leaves_the_other_untouched(
    tmp_path: Path,
) -> None:
    # NUM-CON-000001 has nothing depending on it *from* NUM-CON-000002's
    # direction -- reuse the fixture but change B (the dependent), which
    # nothing requires in turn, so only B should be regenerated.
    _seed_two_concept_chain(tmp_path)
    compiler = FoundationCompiler()

    compiler.compile(tmp_path, incremental=True)
    readmes = _readmes(tmp_path)
    before = _mtimes(readmes)

    _write_entity(
        tmp_path / "knowledge" / "concepts" / "NUM-CON-000002-b",
        id="NUM-CON-000002", type="Concept", status="CANON", version="1.0.0",
        name="B Renamed",
    )

    time.sleep(0.02)
    result = compiler.compile(tmp_path, incremental=True)

    assert result.report.affected_entity_count == 1
    after = _mtimes(readmes)
    assert after["NUM-CON-000002"] != before["NUM-CON-000002"]
    assert after["NUM-CON-000001"] == before["NUM-CON-000001"]


def test_non_incremental_compile_ignores_any_existing_state_and_regenerates_all(
    tmp_path: Path,
) -> None:
    _seed_two_concept_chain(tmp_path)
    compiler = FoundationCompiler()

    compiler.compile(tmp_path, incremental=True)
    readmes = _readmes(tmp_path)
    before = _mtimes(readmes)

    time.sleep(0.02)
    result = compiler.compile(tmp_path)  # default incremental=False

    assert result.success is True
    assert result.report.incremental is False
    assert result.report.affected_entity_count is None
    assert result.report.generated_assets == 2
    after = _mtimes(readmes)
    assert after["NUM-CON-000001"] != before["NUM-CON-000001"]
    assert after["NUM-CON-000002"] != before["NUM-CON-000002"]


def test_a_failed_compile_does_not_persist_incremental_state(tmp_path: Path) -> None:
    _seed_two_concept_chain(tmp_path)
    compiler = FoundationCompiler()
    compiler.compile(tmp_path, incremental=True)

    state_path = tmp_path / "build" / STATE_FILENAME
    saved_before = state_path.read_text(encoding="utf-8")

    # Break the Canon: a duplicate id across two entities is a hard
    # load-time error (context.success False), so generation -- and
    # therefore incremental state persistence -- never runs this time.
    _write_entity(
        tmp_path / "knowledge" / "concepts" / "NUM-CON-000001-duplicate",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name="Duplicate",
    )

    result = compiler.compile(tmp_path, incremental=True)

    assert result.success is False
    assert state_path.read_text(encoding="utf-8") == saved_before


def test_forge_version_mismatch_falls_back_to_a_full_incremental_compile(
    tmp_path: Path,
) -> None:
    _seed_two_concept_chain(tmp_path)
    compiler = FoundationCompiler()
    compiler.compile(tmp_path, incremental=True)

    import json

    state_path = tmp_path / "build" / STATE_FILENAME
    data = json.loads(state_path.read_text(encoding="utf-8"))
    data["forge_version"] = "0.0.0-not-a-real-version"
    state_path.write_text(json.dumps(data), encoding="utf-8")

    readmes = _readmes(tmp_path)
    before = _mtimes(readmes)
    time.sleep(0.02)

    result = compiler.compile(tmp_path, incremental=True)

    assert result.report.incremental is False  # mismatch -- treated as no baseline
    assert result.report.generated_assets == 2
    after = _mtimes(readmes)
    assert after["NUM-CON-000001"] != before["NUM-CON-000001"]
    assert after["NUM-CON-000002"] != before["NUM-CON-000002"]


def test_incremental_output_content_matches_a_full_compile_byte_for_byte(
    tmp_path: Path,
) -> None:
    """Compiler Law #1 concern: incremental mode must never change
    *what* gets written, only *whether* it gets rewritten. Compile the
    same final Canon content two ways -- once as a single full
    compile, once as an incremental compile that starts from a
    different initial state and gets edited into the same final
    content -- and confirm the regenerated file is byte-identical
    either way.
    """

    full_root = tmp_path / "full"
    incremental_root = tmp_path / "incremental"
    full_root.mkdir()
    incremental_root.mkdir()

    _seed_two_concept_chain(full_root)
    _write_entity(
        full_root / "knowledge" / "concepts" / "NUM-CON-000001-a",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name="A Renamed",
    )
    full_result = FoundationCompiler().compile(full_root)
    assert full_result.success is True

    _seed_two_concept_chain(incremental_root)
    incremental_compiler = FoundationCompiler()
    incremental_compiler.compile(incremental_root, incremental=True)
    _write_entity(
        incremental_root / "knowledge" / "concepts" / "NUM-CON-000001-a",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name="A Renamed",
    )
    incremental_result = incremental_compiler.compile(incremental_root, incremental=True)
    assert incremental_result.success is True
    assert incremental_result.report.affected_entity_count == 2

    full_readmes = _readmes(full_root)
    incremental_readmes = _readmes(incremental_root)

    for entity_id in ("NUM-CON-000001", "NUM-CON-000002"):
        assert full_readmes[entity_id].read_text(
            encoding="utf-8"
        ) == incremental_readmes[entity_id].read_text(encoding="utf-8")
