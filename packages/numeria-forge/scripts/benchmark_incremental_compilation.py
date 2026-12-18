#!/usr/bin/env python3
"""Benchmark: incremental vs. full `forge compile` (v0.34.0 --
"Incremental Compilation Completion").

The real Foundation this repository ships (123 `entity.yaml` files)
compiles in well under a second either way -- too small for a full-vs-
incremental gap to mean anything. This script builds a synthetic
Foundation at a chosen size (default 1,000 Concepts, each taught by
its own Lesson/LearningObjective/relationships -- ~4,000 entities
total, the same shape of content the real Canon has, just more of it)
and times three real, complete `FoundationCompiler.compile()` runs
against it:

1. A full compile (`incremental=False`) -- the baseline every
   subsequent number is compared against.
2. A first incremental compile (`incremental=True`) against the same,
   still-unbuilt Foundation -- nothing to diff against yet, so this
   generates everything too (see `IncrementalPlan.is_incremental`);
   included to show incremental compilation's baseline-establishing
   run costs about the same as a full compile, not less.
3. A second incremental compile after changing exactly one entity's
   content -- the steady-state case this whole feature exists for.

Measured, honest result at 500 Concepts (2,500 total entities): a full
compile generates/publishes 3,012 artifacts; a steady-state incremental
recompile after a one-entity change generates 7 -- a ~99.8% reduction
in generation work -- yet wall-clock speedup is only ~1.1x-1.7x. A
`cProfile` run against this fixture shows why: `LoadCanonStage` reads
and PyYAML-parses every `entity.yaml` on every compile, incremental or
not (`compute_state`'s content-hash diff needs each entity's current
content to know what changed), and `write_build_reports` re-serializes
a full report every run. Those two costs are what v0.27.0/v0.34.0's
skip mechanism was never meant to eliminate -- it skips regenerating
and republishing unaffected artifacts, not reloading the Canon. At
this codebase's real size (123 entities) that distinction doesn't
matter; at synthetic scale it's the dominant cost, and it's the honest
ceiling on how much incremental compilation alone can speed up a
build. See docs/architecture/INCREMENTAL_COMPILATION.md for the full
writeup and real numbers.

Not a `pytest` test (a benchmark asserting a specific speedup number
would be flaky across machines/load) -- a standalone script, run
on-demand: `python benchmark_incremental_compilation.py [--entities N]`.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

REPO_SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(REPO_SRC))

import yaml  # noqa: E402


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build_synthetic_foundation(root: Path, entity_count: int) -> None:
    """`entity_count` Concepts, each taught by its own Lesson (with a
    LearningObjective and two relationships), evenly spread across six
    grade bands -- matching the real Canon's shape (Concept <-
    TEACHES_CONCEPT - Lesson -> TEACHES_OBJECTIVE -> LearningObjective)
    just at a size that makes a full-vs-incremental gap measurable.
    """

    if root.exists():
        shutil.rmtree(root)

    _write(
        root / "numeria.yaml",
        (
            "schema_version: \"1.0\"\n\n"
            "foundation:\n"
            "  id: benchmark-foundation\n"
            "  name: Benchmark Foundation\n"
            "  version: \"0.1.0\"\n\n"
            "knowledge_root: knowledge\n\n"
            "workspaces: []\n"
        ),
    )

    _write(
        root / "knowledge" / "ontology" / "relationship-types.yaml",
        yaml.safe_dump(
            {
                "version": "1.0.0",
                "status": "CANON",
                "relationship_types": {
                    "TEACHES_CONCEPT": {
                        "source": "Lesson", "target": "Concept",
                        "category": "learning",
                    },
                    "TEACHES_OBJECTIVE": {
                        "source": "Lesson", "target": "LearningObjective",
                        "category": "learning",
                    },
                },
            },
            sort_keys=False,
        ),
    )

    grade_bands = ["Early", "Explorer", "Adventurer", "Investigator", "Scholar", "Master"]
    _write(
        root / "knowledge" / "curriculum" / "grade-bands.yaml",
        yaml.safe_dump(
            {"grade_bands": {band: {"ages": "n/a"} for band in grade_bands}},
            sort_keys=False,
        ),
    )

    for i in range(1, entity_count + 1):
        suffix = f"{i:06d}"
        concept_id = f"NUM-CON-{suffix}"
        lo_id = f"NUM-LO-{suffix}"
        lesson_id = f"NUM-LESSON-{suffix}"
        # Two relationships per entity need their own distinct 6-digit
        # IDs -- `NUM-REL-######` is a strict fixed-width pattern (see
        # IdentityValidator), no letter suffixes allowed.
        rel_a_suffix = f"{2 * i - 1:06d}"
        rel_b_suffix = f"{2 * i:06d}"
        rel_a_id = f"NUM-REL-{rel_a_suffix}"
        rel_b_id = f"NUM-REL-{rel_b_suffix}"
        band = grade_bands[i % len(grade_bands)]

        _write(
            root / "knowledge" / "concepts" / concept_id / "entity.yaml",
            yaml.safe_dump(
                # No `summary` field: `DuplicateConceptValidator` flags
                # any two Concepts whose text has high word overlap,
                # and templated summaries that differ only by a number
                # (e.g. "Synthetic benchmark concept number {i}.")
                # collide pairwise -- O(entity_count^2) WARNING
                # diagnostics that swamp both validation and report
                # serialization and have nothing to do with what this
                # benchmark measures. Real Concepts have distinct
                # hand-written summaries; omitting the field entirely
                # (optional per `REQUIRED_FIELDS_BY_TYPE`) is more
                # honest than faking distinct text that isn't.
                {
                    "id": concept_id, "type": "Concept", "status": "CANON",
                    "version": "1.0.0", "name": f"Concept {i}",
                },
                sort_keys=False,
            ),
        )
        _write(
            root / "knowledge" / "learning-objectives" / lo_id / "entity.yaml",
            yaml.safe_dump(
                {
                    "id": lo_id, "type": "LearningObjective", "status": "CANON",
                    "version": "1.0.0", "name": f"Objective {i}",
                    "objective": f"Learn concept {i}.", "grade_band": band,
                },
                sort_keys=False,
            ),
        )
        _write(
            root / "knowledge" / "lessons" / lesson_id / "entity.yaml",
            yaml.safe_dump(
                {
                    "id": lesson_id, "type": "Lesson", "status": "CANON",
                    "version": "1.0.0", "name": f"Lesson {i}", "grade_band": band,
                    "primary_concept": concept_id,
                    "primary_learning_objective": lo_id,
                },
                sort_keys=False,
            ),
        )
        _write(
            root / "knowledge" / "relationships" / rel_a_id / "entity.yaml",
            yaml.safe_dump(
                {
                    "id": rel_a_id, "type": "TEACHES_CONCEPT",
                    "status": "CANON", "version": "1.0.0",
                    "source": {"id": lesson_id, "type": "Lesson"},
                    "target": {"id": concept_id, "type": "Concept"},
                },
                sort_keys=False,
            ),
        )
        _write(
            root / "knowledge" / "relationships" / rel_b_id / "entity.yaml",
            yaml.safe_dump(
                {
                    "id": rel_b_id, "type": "TEACHES_OBJECTIVE",
                    "status": "CANON", "version": "1.0.0",
                    "source": {"id": lesson_id, "type": "Lesson"},
                    "target": {"id": lo_id, "type": "LearningObjective"},
                },
                sort_keys=False,
            ),
        )


def change_one_entity(root: Path) -> None:
    """Touch exactly one Concept's content -- the steady-state
    "someone edited one file" case."""

    path = root / "knowledge" / "concepts" / "NUM-CON-000001" / "entity.yaml"
    data = yaml.safe_load(path.read_text())
    data["summary"] = "This concept's summary was just edited by the benchmark."
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entities", type=int, default=1000)
    parser.add_argument("--root", type=Path, default=Path("/tmp/forge-benchmark"))
    args = parser.parse_args()

    # canon-write-integrity G7: this script generates its own IDs, so it
    # must only ever build its synthetic foundation in a scratch folder.
    import tempfile

    root = args.root.resolve()
    temp = Path(tempfile.gettempdir()).resolve()
    if temp not in root.parents and root != temp:
        parser.error(f"--root must be inside the temp folder ({temp}); got {root}")
    for candidate in (root, *root.parents):
        if (candidate / "canon-integrity" / "ledger.tsv").is_file():
            parser.error(f"--root {root} is inside a managed Canon repository; refusing.")

    from numeria_forge.compiler.foundation_compiler import FoundationCompiler

    full_root = args.root / "full"
    incremental_root = args.root / "incremental"

    print(f"Building a synthetic Foundation with {args.entities} Concepts "
          f"({args.entities * 5} entities total: Concept + LearningObjective + "
          "Lesson + 2 relationships each)...")
    build_synthetic_foundation(full_root, args.entities)
    build_synthetic_foundation(incremental_root, args.entities)
    print("Done.\n")

    # 1. Full compile.
    started = time.perf_counter()
    full_result = FoundationCompiler().compile(full_root, incremental=False)
    full_seconds = time.perf_counter() - started
    assert full_result.report.success, "benchmark Foundation must compile cleanly"

    # 2. First incremental compile (baseline-establishing -- nothing
    #    to diff against yet).
    compiler = FoundationCompiler()
    started = time.perf_counter()
    baseline_result = compiler.compile(incremental_root, incremental=True)
    baseline_seconds = time.perf_counter() - started
    assert baseline_result.report.success
    assert baseline_result.report.incremental is False

    # 3. Second incremental compile, after changing exactly one entity.
    change_one_entity(incremental_root)
    started = time.perf_counter()
    steady_state_result = compiler.compile(incremental_root, incremental=True)
    steady_state_seconds = time.perf_counter() - started
    assert steady_state_result.report.success
    assert steady_state_result.report.incremental is True

    print(f"{'Run':<45}{'Wall time':>12}{'Affected':>12}{'Generated':>12}")
    print("-" * 81)
    print(f"{'1. Full compile (incremental=False)':<45}{full_seconds:>10.3f}s"
          f"{'n/a':>12}{full_result.report.generated_assets:>12}")
    print(f"{'2. First incremental compile (baseline)':<45}{baseline_seconds:>10.3f}s"
          f"{'n/a':>12}{baseline_result.report.generated_assets:>12}")
    print(f"{'3. Incremental after changing 1 entity':<45}{steady_state_seconds:>10.3f}s"
          f"{steady_state_result.report.affected_entity_count:>12}"
          f"{steady_state_result.report.generated_assets:>12}")
    print()
    print(f"Speedup (run 1 / run 3): {full_seconds / steady_state_seconds:.1f}x")


if __name__ == "__main__":
    main()
