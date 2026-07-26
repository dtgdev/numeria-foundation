"""Enforce Compiler Law #1: compilation is deterministic.

    Same Canon + Same Compiler Version = Identical Output

Rather than just asserting this in prose (governance/COMPILER_LAWS.md),
this test proves it: build the same fixture Canon in two independent
directories, compile each, and assert every observable output --
the Compilation Report, every generated artifact's content, and every
byte written under build/ -- is identical between the two. If a future
change introduces a timestamp, a random id, or anything else
non-reproducible, this test is where it would show up as a diff
between `result_a` and `result_b` despite compiling from identical
source content.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from numeria_forge.compiler import FoundationCompiler


def _report_dict_excluding_duration(report) -> dict:
    """The report as a dict, minus `duration_seconds` and
    `provenance.compilation_id`/`provenance.compiled_at`.

    v0.19.0 -- "Compiler Hardening" -- added wall-clock duration
    timing to `CompilationReport`. It is, by construction, never
    reproducible between two separate compiles (even of byte-identical
    Canon content, the two runs take different amounts of wall-clock
    time) -- so it is deliberately excluded from this determinism
    comparison, exactly as documented in
    `docs/architecture/ADR-0008-compiler-hardening.md`'s "Consequences"
    section.

    v0.23.0 -- `CompilationProvenance.compilation_id`/`compiled_at` are
    the same kind of field: a fresh UUID and timestamp generated once
    per `FoundationCompiler.compile()` call, never reproducible between
    two runs by construction (see `packaging.record.
    CompilationProvenance`'s own docstring). Popped the same way --
    `project_name`/`project_version`/`forge_version`/`schema_version`
    inside `provenance` are left in place and still compared, since
    those genuinely must match between two compiles of the same Canon.

    v0.36.0 -- "Build Reports" -- `stage_timings[*].duration_seconds`
    is the same kind of per-run wall-clock value as the top-level
    `duration_seconds` above and gets the same treatment: popped per
    entry rather than dropping the whole `stage_timings` list, since
    the stage *names* and their *order* are exactly the determinism
    property this test exists to check. `published_artifacts` needs no
    special handling -- this test recompiles the same directory twice,
    so the exact same files are published both times, unlike the
    full-vs-incremental comparison in `test_incremental_stable_output.py`
    where fewer republished artifacts is the (correct) point.
    `published_artifacts[*].path` is normalized to a build/-relative
    string for the same reason every other absolute-path-bearing field
    in this fixture is deliberately avoided (see the comments in
    `build_fixture()`) -- unlike a diagnostic's `location`, a publish
    destination can't simply be avoided (every real compile publishes
    something), so it's normalized instead of dodged.

    Everything else in the report -- entity counts, diagnostics, graph
    statistics, published/generated asset counts, package results and
    artifact checksums -- remains part of the byte-identical contract.
    """

    data = json.loads(report.to_json())
    data.pop("duration_seconds", None)
    if data.get("provenance"):
        data["provenance"].pop("compilation_id", None)
        data["provenance"].pop("compiled_at", None)
    for timing in data.get("stage_timings", []):
        timing.pop("duration_seconds", None)
        timing.pop("metrics", None)
    for artifact in data.get("published_artifacts", []):
        artifact["path"] = artifact["path"].split("/build/", 1)[-1]
    return data

def _write_entity(directory: Path, **fields: object) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "entity.yaml").write_text(
        yaml.safe_dump(fields, sort_keys=False), encoding="utf-8"
    )


def build_fixture(root: Path) -> None:
    """A small, deliberately varied Canon: a Character (readme +
    character_card), a Lesson (routed to lessons/), a REQUIRES
    relationship between two Concepts (exercises the dependency graph
    and topological order), and one hand-authored package (exercises
    the per-package manifest pipeline too)."""

    root.mkdir(parents=True, exist_ok=True)

    (root / "numeria.yaml").write_text(
        """
schema_version: "1.0"

foundation:
  id: determinism-fixture
  name: Determinism Fixture
  version: "0.1.0"

knowledge_root: knowledge

package_workspaces:
  - packages/example
""".strip(),
        encoding="utf-8",
    )

    knowledge_root = root / "knowledge"

    _write_entity(
        knowledge_root / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        slug="derivative",
        role="Detective of Change",
        # v0.21.0: both fields exist specifically so this fixture
        # doesn't trip the two new WARNING-severity default validators
        # (orphaned entity, missing illustration) -- their diagnostics
        # carry an absolute `location` path that would otherwise
        # differ between root_a/root_b, breaking this exact
        # cross-directory determinism comparison. See the matching
        # REPRESENTED_BY relationship added below.
        artwork_prompt="A detective figure made of shifting light, "
        "tracking the rate of change through a city of curves.",
    )
    _write_entity(
        knowledge_root / "concepts" / "NUM-CON-000001-limit",
        id="NUM-CON-000001",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Limit",
        slug="limit",
    )
    _write_entity(
        knowledge_root / "concepts" / "NUM-CON-000002-derivative",
        id="NUM-CON-000002",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        slug="derivative",
    )
    _write_entity(
        knowledge_root / "lessons" / "NUM-LESSON-000001",
        id="NUM-LESSON-000001",
        type="Lesson",
        status="CANON",
        version="1.0.0",
        name="Intro to Derivatives",
        grade_band="6-8",
        primary_concept="derivative",
        primary_learning_objective="understand rate of change",
        # v0.22.0: exists specifically so this fixture doesn't trip
        # CompileCurriculumStage's new WARNING-severity
        # "missing estimated_duration_minutes" pacing diagnostic --
        # its Diagnostic carries an absolute `location` path that
        # would otherwise differ between root_a/root_b, breaking this
        # exact cross-directory determinism comparison. Same reasoning
        # as the v0.21.0 artwork_prompt/REPRESENTED_BY additions above.
        estimated_duration_minutes=45,
    )
    _write_entity(
        knowledge_root / "objectives" / "NUM-LO-000001",
        id="NUM-LO-000001",
        type="LearningObjective",
        status="CANON",
        version="1.0.0",
        name="Understand Rate of Change",
        objective="Explain how a derivative measures rate of change.",
        grade_band="6-8",
    )
    _write_entity(
        knowledge_root / "scenes" / "NUM-SCN-000001",
        id="NUM-SCN-000001",
        type="Scene",
        status="CANON",
        version="1.0.0",
        name="Opening Scene",
    )
    _write_entity(
        knowledge_root / "relationships" / "NUM-REL-000001",
        id="NUM-REL-000001",
        type="REQUIRES",
        status="CANON",
        version="1.0.0",
        source={"id": "NUM-CON-000002", "type": "Concept"},
        target={"id": "NUM-CON-000001", "type": "Concept"},
    )
    _write_entity(
        knowledge_root / "relationships" / "NUM-REL-000002",
        id="NUM-REL-000002",
        type="TEACHES_CONCEPT",
        status="CANON",
        version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-CON-000002", "type": "Concept"},
    )
    _write_entity(
        knowledge_root / "relationships" / "NUM-REL-000003",
        id="NUM-REL-000003",
        type="TEACHES_OBJECTIVE",
        status="CANON",
        version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-LO-000001", "type": "LearningObjective"},
    )
    _write_entity(
        knowledge_root / "relationships" / "NUM-REL-000004",
        id="NUM-REL-000004",
        type="USES_SCENE",
        status="CANON",
        version="1.0.0",
        source={"id": "NUM-LESSON-000001", "type": "Lesson"},
        target={"id": "NUM-SCN-000001", "type": "Scene"},
    )
    _write_entity(
        knowledge_root / "relationships" / "NUM-REL-000005",
        id="NUM-REL-000005",
        type="REPRESENTED_BY",
        status="CANON",
        version="1.0.0",
        # v0.21.0: connects NUM-CHR-000001 so it isn't reported as an
        # orphaned entity -- see the artwork_prompt comment above.
        source={"id": "NUM-CON-000002", "type": "Concept"},
        target={"id": "NUM-CHR-000001", "type": "Character"},
    )

    # v0.22.0: declares "6-8" so this fixture doesn't trip
    # CurriculumPlanner's "grade-band-catalog-error"/
    # "unknown-grade-band" WARNING diagnostics either -- their
    # messages embed the catalog's absolute path, which would
    # otherwise differ between root_a/root_b, breaking this exact
    # cross-directory determinism comparison. Same reasoning as the
    # artwork_prompt/estimated_duration_minutes additions above.
    curriculum_dir = knowledge_root / "curriculum"
    curriculum_dir.mkdir(parents=True, exist_ok=True)
    (curriculum_dir / "grade-bands.yaml").write_text(
        'grade_bands:\n  "6-8":\n    ages: "11-14"\n', encoding="utf-8"
    )

    ontology_dir = knowledge_root / "ontology"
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
  TEACHES_CONCEPT:
    source: Lesson
    target: Concept
  TEACHES_OBJECTIVE:
    source: Lesson
    target: LearningObjective
  USES_SCENE:
    source: Lesson
    target: Scene
  REPRESENTED_BY:
    source: Concept
    target: Character
""".strip(),
        encoding="utf-8",
    )

    package_directory = root / "packages" / "example" / "derivative"
    package_directory.mkdir(parents=True, exist_ok=True)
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


def test_compile_is_deterministic_across_independent_directories(
    tmp_path: Path,
) -> None:
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    build_fixture(root_a)
    build_fixture(root_b)

    result_a = FoundationCompiler().compile(root_a)
    result_b = FoundationCompiler().compile(root_b)

    assert result_a.success is True
    assert result_b.success is True

    # The full Compilation Report must be identical -- except
    # `duration_seconds`, which is wall-clock and never reproducible
    # by construction (see `_report_dict_excluding_duration` above).
    assert _report_dict_excluding_duration(
        result_a.report
    ) == _report_dict_excluding_duration(result_b.report)

    # Every generated (Canon-driven) asset's destination + content.
    generated_a = sorted(
        (str(a.destination), a.content) for a in result_a.context.generated_assets
    )
    generated_b = sorted(
        (str(a.destination), a.content) for a in result_b.context.generated_assets
    )
    assert generated_a == generated_b
    assert len(generated_a) > 0  # sanity: the fixture actually produces output

    # The topological order (node ids only -- ids differ trivially by
    # construction here, but the *ordering logic* must agree).
    assert result_a.context.topological_order == result_b.context.topological_order

    # Every package artifact's destination + content.
    package_artifacts_a = sorted(
        (str(artifact.destination), artifact.content)
        for package_context in result_a.package_results
        for artifact in package_context.artifacts
    )
    package_artifacts_b = sorted(
        (str(artifact.destination), artifact.content)
        for package_context in result_b.package_results
        for artifact in package_context.artifacts
    )
    assert package_artifacts_a == package_artifacts_b
    assert len(package_artifacts_a) > 0

    # Every byte written under build/, relative path and content both.
    def build_tree(root: Path) -> dict[Path, bytes]:
        build_dir = root / "build"
        return {
            path.relative_to(build_dir): path.read_bytes()
            for path in build_dir.rglob("*")
            if path.is_file()
        }

    tree_a = build_tree(root_a)
    tree_b = build_tree(root_b)

    assert set(tree_a.keys()) == set(tree_b.keys())
    assert len(tree_a) > 0

    # build/reports/compile.json embeds duration_seconds -- wall-clock,
    # never reproducible by construction (see
    # _report_dict_excluding_duration above). Compare it with that one
    # field excluded; every other byte under build/, including
    # build/reports/diagnostics.{json,md}, must still match exactly.
    compile_json_path = Path("reports/compile.json")

    for relative_path in tree_a:
        if relative_path == compile_json_path:
            data_a = json.loads(tree_a[relative_path])
            data_b = json.loads(tree_b[relative_path])
            data_a.pop("duration_seconds", None)
            data_b.pop("duration_seconds", None)
            if data_a.get("provenance"):
                data_a["provenance"].pop("compilation_id", None)
                data_a["provenance"].pop("compiled_at", None)
            if data_b.get("provenance"):
                data_b["provenance"].pop("compilation_id", None)
                data_b["provenance"].pop("compiled_at", None)
            # v0.36.0 -- "Build Reports": same normalization as
            # _report_dict_excluding_duration above (stage_timings'
            # per-entry wall-clock, published_artifacts' absolute
            # root-dependent paths) -- this block re-reads compile.json
            # from disk instead of reusing that helper, so it needs
            # its own copy.
            for data in (data_a, data_b):
                for timing in data.get("stage_timings", []):
                    timing.pop("duration_seconds", None)
                    timing.pop("metrics", None)
                for artifact in data.get("published_artifacts", []):
                    artifact["path"] = artifact["path"].split("/build/", 1)[-1]
            assert data_a == data_b, (
                "build/reports/compile.json differs (beyond duration_seconds) "
                "between two compiles of an identical Canon -- Compiler Law #1 "
                "violation"
            )
            continue

        assert tree_a[relative_path] == tree_b[relative_path], (
            f"build/{relative_path} differs between two compiles of an "
            "identical Canon -- Compiler Law #1 violation"
        )


def test_recompiling_the_same_directory_overwrites_identically(
    tmp_path: Path,
) -> None:
    build_fixture(tmp_path)

    first = FoundationCompiler().compile(tmp_path)
    second = FoundationCompiler().compile(tmp_path)

    assert _report_dict_excluding_duration(
        first.report
    ) == _report_dict_excluding_duration(second.report)

    build_dir = tmp_path / "build"
    readme = (
        build_dir
        / "canon"
        / "character"
        / "NUM-CHR-000001-derivative"
        / "README.md"
    )
    assert readme.is_file()


# v0.37.0 -- "Parallel Compilation": parallel=True must produce
# byte-identical build/ output to parallel=False for the same Canon --
# threading only changes CanonLoader's read+parse scheduling, never
# the deterministic, sequential order results get merged in.

def test_parallel_load_produces_identical_output_to_sequential(
    tmp_path: Path,
) -> None:
    root_sequential = tmp_path / "sequential"
    root_parallel = tmp_path / "parallel"
    build_fixture(root_sequential)
    build_fixture(root_parallel)

    result_sequential = FoundationCompiler().compile(root_sequential, parallel=False)
    result_parallel = FoundationCompiler().compile(root_parallel, parallel=True)

    assert result_sequential.success is True
    assert result_parallel.success is True

    data_sequential = json.loads(result_sequential.report.to_json())
    data_parallel = json.loads(result_parallel.report.to_json())

    for data in (data_sequential, data_parallel):
        data.pop("duration_seconds", None)
        if data.get("provenance"):
            data["provenance"].pop("compilation_id", None)
            data["provenance"].pop("compiled_at", None)
        for timing in data.get("stage_timings", []):
            timing.pop("duration_seconds", None)
            timing.pop("metrics", None)
        for artifact in data.get("published_artifacts", []):
            artifact["path"] = artifact["path"].split("/build/", 1)[-1]

    assert data_sequential == data_parallel, (
        "forge compile --parallel produced different output than a "
        "sequential compile of the identical Canon -- Compiler Law #1 "
        "violation"
    )


# v0.38.0 -- "Persistent Canon Caching": cache=True must produce
# byte-identical build/ output to cache=False, and a warm-cache
# compile must match a cold-cache compile of the same Canon.

def test_cache_produces_identical_output_to_no_cache(tmp_path: Path) -> None:
    root_no_cache = tmp_path / "no-cache"
    root_cache = tmp_path / "cache"
    build_fixture(root_no_cache)
    build_fixture(root_cache)

    result_no_cache = FoundationCompiler().compile(root_no_cache, cache=False)
    result_cache = FoundationCompiler().compile(root_cache, cache=True)

    assert result_no_cache.success is True
    assert result_cache.success is True

    data_no_cache = json.loads(result_no_cache.report.to_json())
    data_cache = json.loads(result_cache.report.to_json())

    for data in (data_no_cache, data_cache):
        data.pop("duration_seconds", None)
        if data.get("provenance"):
            data["provenance"].pop("compilation_id", None)
            data["provenance"].pop("compiled_at", None)
        for timing in data.get("stage_timings", []):
            timing.pop("duration_seconds", None)
            timing.pop("metrics", None)
        for artifact in data.get("published_artifacts", []):
            artifact["path"] = artifact["path"].split("/build/", 1)[-1]

    assert data_no_cache == data_cache, (
        "forge compile --cache produced different output than an "
        "uncached compile of the identical Canon -- Compiler Law #1 "
        "violation"
    )


def test_warm_cache_compile_matches_cold_cache_compile(tmp_path: Path) -> None:
    build_fixture(tmp_path)

    first = FoundationCompiler().compile(tmp_path, cache=True)
    second = FoundationCompiler().compile(tmp_path, cache=True)

    assert first.success is True
    assert second.success is True

    assert _report_dict_excluding_duration(
        first.report
    ) == _report_dict_excluding_duration(second.report)


# v0.41.0 -- "Compiler Profiling": profile=True must produce a
# byte-identical CompilationReport to profile=False -- profiling is
# purely observational and must never change what gets built or what
# the report says was built.

def test_profile_produces_identical_report_to_no_profile(tmp_path: Path) -> None:
    root_no_profile = tmp_path / "no-profile"
    root_profile = tmp_path / "profile"
    build_fixture(root_no_profile)
    build_fixture(root_profile)

    result_no_profile = FoundationCompiler().compile(root_no_profile, profile=False)
    result_profile = FoundationCompiler().compile(root_profile, profile=True)

    assert result_no_profile.success is True
    assert result_profile.success is True

    data_no_profile = json.loads(result_no_profile.report.to_json())
    data_profile = json.loads(result_profile.report.to_json())

    for data in (data_no_profile, data_profile):
        data.pop("duration_seconds", None)
        if data.get("provenance"):
            data["provenance"].pop("compilation_id", None)
            data["provenance"].pop("compiled_at", None)
        for timing in data.get("stage_timings", []):
            timing.pop("duration_seconds", None)
            timing.pop("metrics", None)
        for artifact in data.get("published_artifacts", []):
            artifact["path"] = artifact["path"].split("/build/", 1)[-1]

    assert data_no_profile == data_profile, (
        "forge compile --profile produced different output than an "
        "unprofiled compile of the identical Canon -- Compiler Law #1 "
        "violation"
    )
