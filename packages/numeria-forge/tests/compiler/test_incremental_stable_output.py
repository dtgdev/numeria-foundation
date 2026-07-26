"""Golden test: an incremental compile's `build/` tree is byte-for-byte
stable (v0.34.0 -- "Incremental Compilation Completion").

v0.27.0 introduced the skip mechanism; `test_incremental_compilation.py`
proves individual files aren't rewritten when unaffected (via mtimes),
and `test_incremental.py` unit-tests the change-detection module in
isolation -- but nothing before this version proved the *end result*.
An incremental compile that skips regenerating some files is only
correct if the files it *doesn't* touch are still exactly what a full
compile would have produced. That's the property "Build cache" /
"Stable incremental outputs" (the roadmap's own words) actually asks
for: `build/` under a content-hash-based skip mechanism *is* the
cache, and its correctness is exactly "every file, incremental or
full, matches the full-compile answer" -- not a separate blob store to
build and separately verify.

Excluded from comparison, deliberately: `build/reports/compile.json`'s
`provenance.compilation_id`/`compiled_at` (a fresh UUID/timestamp every
compile by design -- `CompilationProvenance`'s own docstring already
excludes these from any determinism comparison) and `duration_seconds`
(wall-clock, never claimed deterministic). `build/.forge-incremental-state.json`
itself is compiler-internal bookkeeping, not a build *output* a
consumer would read, and only exists on the incremental side (a full
compile never writes it) -- excluded from the file-set comparison for
that reason, not because its content doesn't matter (`test_incremental.py`
already covers its content directly). `stage_timings[*].duration_seconds`
(v0.36.0 -- "Build Reports") is the same kind of wall-clock value as
the top-level `duration_seconds` and gets the same treatment: stripped
per-entry rather than the whole key dropped, since the *names* and
*order* of stage_timings entries are exactly the determinism property
this test exists to check (full and incremental compiles must run the
identical stage sequence).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import yaml

from numeria_forge.compiler import FoundationCompiler
from numeria_forge.compiler.incremental import STATE_FILENAME

_EXCLUDED_FILENAMES = {STATE_FILENAME}
_EXCLUDED_PROVENANCE_FIELDS = ("compilation_id", "compiled_at")
#: Fields on `compile.json` that legitimately, correctly differ
#: between a full compile and an incremental one *by design* -- an
#: incremental compile is supposed to report fewer affected entities
#: and fewer republished assets than a full compile of the same
#: state; that's the feature working, not build output drifting. Only
#: these bookkeeping-about-the-compile fields are excluded -- the
#: actual generated file *contents* (including every diagnostic) are
#: still compared in full.
_EXCLUDED_TOP_LEVEL_REPORT_FIELDS = (
    "incremental",
    "affected_entity_count",
    "assets_published",
    "generated_assets",
    "published_by_format",
    # v0.36.0 -- "Build Reports": published_artifacts is built from
    # context.published_assets, exactly the same per-compile
    # bookkeeping published_by_format/assets_published already are --
    # an incremental compile legitimately republishes fewer (or zero)
    # artifacts than a full compile of the same state, by design.
    "published_artifacts",
    # v0.42.0 -- "Stage Metrics": stale_artifacts_deleted only has
    # anything to report when a *previous* compile's now-stale output
    # actually existed on disk to delete -- an incremental compile
    # following a removal legitimately deletes real files, while a
    # from-scratch full compile of the same final state (this test's
    # comparison baseline) never had anything stale to begin with.
    "stale_artifacts_deleted",
)


def _write_entity(path: Path, **fields: object) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


def _write_numeria_yaml(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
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


def _write_ontology(root: Path) -> None:
    ontology_dir = root / "knowledge" / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        yaml.safe_dump(
            {
                "version": "1.0.0",
                "status": "CANON",
                "relationship_types": {
                    "TEACHES_CONCEPT": {
                        "source": "Lesson",
                        "target": "Concept",
                        "category": "learning",
                    },
                    "TEACHES_OBJECTIVE": {
                        "source": "Lesson",
                        "target": "LearningObjective",
                        "category": "learning",
                    },
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )


def _write_grade_bands(root: Path) -> None:
    curriculum_dir = root / "knowledge" / "curriculum"
    curriculum_dir.mkdir(parents=True, exist_ok=True)
    (curriculum_dir / "grade-bands.yaml").write_text(
        yaml.safe_dump({"grade_bands": {"Early": {"ages": "5-7"}}}, sort_keys=False),
        encoding="utf-8",
    )


def _seed_foundation(root: Path, *, concept_name: str = "A") -> None:
    """A Concept, a LearningObjective, and a Lesson that teaches both
    -- enough real content to exercise GenerateMissingAssetsStage,
    CompileLessonsStage, and CompileCurriculumStage all at once."""

    _write_numeria_yaml(root)
    _write_ontology(root)
    _write_grade_bands(root)

    _write_entity(
        root / "knowledge" / "concepts" / "NUM-CON-000001",
        id="NUM-CON-000001", type="Concept", status="CANON", version="1.0.0",
        name=concept_name,
    )
    _write_entity(
        root / "knowledge" / "learning-objectives" / "NUM-LO-000001",
        id="NUM-LO-000001", type="LearningObjective", status="CANON",
        version="1.0.0", name="Objective 1", objective="Learn it",
        grade_band="Early",
    )
    _write_entity(
        root / "knowledge" / "lessons" / "NUM-LESSON-000001",
        id="NUM-LESSON-000001", type="Lesson", status="CANON", version="1.0.0",
        name="Lesson 1", grade_band="Early", primary_concept="NUM-CON-000001",
        primary_learning_objective="NUM-LO-000001",
    )
    _write_entity(
        root / "knowledge" / "relationships" / "NUM-REL-000001",
        id="NUM-REL-000001", type="TEACHES_CONCEPT", status="CANON", version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-CON-000001", "type": "Concept"},
    )
    _write_entity(
        root / "knowledge" / "relationships" / "NUM-REL-000002",
        id="NUM-REL-000002", type="TEACHES_OBJECTIVE", status="CANON", version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-LO-000001", "type": "LearningObjective"},
    )


def _normalize_report_json(raw: bytes) -> bytes:
    data = json.loads(raw)
    provenance = data.get("provenance")
    if isinstance(provenance, dict):
        for field in _EXCLUDED_PROVENANCE_FIELDS:
            provenance.pop(field, None)
    data.pop("duration_seconds", None)
    for field in _EXCLUDED_TOP_LEVEL_REPORT_FIELDS:
        data.pop(field, None)
    for timing in data.get("stage_timings", []):
        timing.pop("duration_seconds", None)
        timing.pop("metrics", None)
    return json.dumps(data, sort_keys=True, indent=2).encode("utf-8")


def _snapshot(build_dir: Path) -> dict[str, bytes]:
    """Every file under `build/`, relative path -> content, with the
    one known-non-deterministic *value* (compile.json's provenance
    timestamp/id and duration) normalized away, the incremental state
    file itself excluded (see module docstring), and every occurrence
    of this compile's own absolute foundation root replaced with a
    fixed placeholder. That last substitution isn't papering over a
    real difference: diagnostics legitimately embed each entity's
    absolute `source_path`, and this test intentionally compiles two
    *separate* directories (`full/`, `incremental/`) so it can run
    both compiles independently -- their paths differing is an
    artifact of the test's own setup, not something either compiler
    run got wrong.
    """

    foundation_root = build_dir.parent
    root_bytes = str(foundation_root).encode("utf-8")
    snapshot: dict[str, bytes] = {}

    for path in sorted(build_dir.rglob("*")):
        if not path.is_file():
            continue

        if path.name in _EXCLUDED_FILENAMES:
            continue

        relative = str(path.relative_to(build_dir))
        content = path.read_bytes()

        if relative == "reports/compile.json":
            content = _normalize_report_json(content)

        content = content.replace(root_bytes, b"<FOUNDATION_ROOT>")

        snapshot[relative] = content

    return snapshot


def test_incremental_baseline_matches_a_full_compile(tmp_path: Path) -> None:
    """A first-ever incremental compile (nothing to diff against yet,
    so it generates everything -- exactly like a full compile) must
    produce byte-identical `build/` output to an actual full compile
    of the same Canon."""

    full_root = tmp_path / "full"
    incremental_root = tmp_path / "incremental"
    _seed_foundation(full_root)
    _seed_foundation(incremental_root)

    full_result = FoundationCompiler().compile(full_root, incremental=False)
    incremental_result = FoundationCompiler().compile(
        incremental_root, incremental=True
    )

    assert full_result.report.success is True
    assert incremental_result.report.success is True
    assert incremental_result.report.incremental is False  # nothing to diff against yet

    assert _snapshot(full_root / "build") == _snapshot(incremental_root / "build")


def test_incremental_noop_recompile_matches_a_full_compile(tmp_path: Path) -> None:
    """A *second* incremental compile with nothing changed (the
    steady-state case this whole feature exists for) must still match
    a full compile byte-for-byte -- proving the skip mechanism doesn't
    silently drift `build/` away from what full regeneration would
    produce."""

    full_root = tmp_path / "full"
    incremental_root = tmp_path / "incremental"
    _seed_foundation(full_root)
    _seed_foundation(incremental_root)

    full_result = FoundationCompiler().compile(full_root, incremental=False)

    compiler = FoundationCompiler()
    compiler.compile(incremental_root, incremental=True)
    incremental_result = compiler.compile(incremental_root, incremental=True)

    assert full_result.report.success is True
    assert incremental_result.report.success is True
    assert incremental_result.report.incremental is True
    assert incremental_result.report.affected_entity_count == 0

    assert _snapshot(full_root / "build") == _snapshot(incremental_root / "build")


def test_incremental_recompile_after_a_real_change_matches_a_fresh_full_compile(
    tmp_path: Path,
) -> None:
    """The interesting case: change one real entity, recompile
    incrementally, and confirm the result matches what compiling the
    *new* state from scratch would produce -- not just "some file
    changed," but "the right, complete answer.\""""

    full_root = tmp_path / "full"
    incremental_root = tmp_path / "incremental"
    _seed_foundation(full_root, concept_name="A")
    _seed_foundation(incremental_root, concept_name="A")

    compiler = FoundationCompiler()
    compiler.compile(incremental_root, incremental=True)

    # Change the Concept's name on both sides identically -- one via
    # a fresh full compile of the changed state, one via an
    # incremental recompile of the same change.
    _seed_foundation(full_root, concept_name="A Renamed")
    _seed_foundation(incremental_root, concept_name="A Renamed")

    full_result = FoundationCompiler().compile(full_root, incremental=False)
    incremental_result = compiler.compile(incremental_root, incremental=True)

    assert full_result.report.success is True
    assert incremental_result.report.success is True
    assert incremental_result.report.incremental is True
    assert incremental_result.report.affected_entity_count > 0

    assert _snapshot(full_root / "build") == _snapshot(incremental_root / "build")


def test_incremental_after_a_removal_matches_a_fresh_full_compile(
    tmp_path: Path,
) -> None:
    """v0.34.0's artifact invalidation, proven the same way: remove a
    real entity, recompile incrementally, and confirm the result
    (including the *absence* of that entity's former build output)
    matches a fresh full compile of the now-smaller Canon."""

    full_root = tmp_path / "full"
    incremental_root = tmp_path / "incremental"
    _seed_foundation(full_root)
    _seed_foundation(incremental_root)

    compiler = FoundationCompiler()
    compiler.compile(incremental_root, incremental=True)

    # Remove the Lesson (and its now-dangling relationships) on both
    # sides identically.
    for root in (full_root, incremental_root):
        shutil.rmtree(root / "knowledge" / "lessons" / "NUM-LESSON-000001")
        shutil.rmtree(root / "knowledge" / "relationships" / "NUM-REL-000001")
        shutil.rmtree(root / "knowledge" / "relationships" / "NUM-REL-000002")

    full_result = FoundationCompiler().compile(full_root, incremental=False)
    incremental_result = compiler.compile(incremental_root, incremental=True)

    assert full_result.report.success is True
    assert incremental_result.report.success is True

    full_snapshot = _snapshot(full_root / "build")
    incremental_snapshot = _snapshot(incremental_root / "build")

    assert not any(path.startswith("lessons/lesson/NUM-LESSON-000001") for path in full_snapshot)
    assert not any(
        path.startswith("lessons/lesson/NUM-LESSON-000001") for path in incremental_snapshot
    )
    assert full_snapshot == incremental_snapshot

    # v0.42.0 -- "Stage Metrics": the fresh full compile never had
    # NUM-LESSON-000001's files to begin with, so it deletes nothing;
    # the incremental compile actually removes them from build/ on
    # disk, which is exactly what context.stale_artifacts_deleted
    # (surfaced on CompilationReport) exists to count.
    assert full_result.report.stale_artifacts_deleted == 0
    assert incremental_result.report.stale_artifacts_deleted > 0
