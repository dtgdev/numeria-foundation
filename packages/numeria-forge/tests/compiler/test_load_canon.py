from pathlib import Path

from numeria_forge.compiler import CompilerContext
from numeria_forge.compiler.stages import LoadCanonStage


def write_entity(path: Path, **fields) -> None:
    path.mkdir(parents=True, exist_ok=True)
    lines = [f"{key}: {value}" for key, value in fields.items()]
    (path / "entity.yaml").write_text("\n".join(lines), encoding="utf-8")


def test_load_canon_stage_populates_context(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
    )

    context = CompilerContext(project_root=tmp_path)

    LoadCanonStage(knowledge_root=tmp_path).execute(context)

    assert context.loaded_canon is not None
    assert len(context.loaded_canon) == 1


def test_load_canon_stage_defaults_to_knowledge_subdirectory(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "knowledge" / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
    )

    context = CompilerContext(project_root=tmp_path, source_directory=tmp_path)

    LoadCanonStage().execute(context)

    assert len(context.loaded_canon) == 1


# v0.37.0 -- "Parallel Compilation": the parallel= flag threads through
# to CanonLoader.load() unchanged.

def test_load_canon_stage_parallel_flag_produces_the_same_canon(
    tmp_path: Path,
) -> None:
    for name in ("a", "b", "c"):
        write_entity(
            tmp_path / "concepts" / name,
            id=f"NUM-CON-{name}", type="Concept", status="CANON",
            version="1.0.0",
        )

    context_sequential = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path, parallel=False).execute(
        context_sequential
    )

    context_parallel = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path, parallel=True).execute(
        context_parallel
    )

    assert set(context_sequential.loaded_canon.entities) == set(
        context_parallel.loaded_canon.entities
    )


def test_load_canon_stage_defaults_to_non_parallel(tmp_path: Path) -> None:
    """parallel=False is the default -- forge compile without
    --parallel behaves exactly as it did before this version."""

    write_entity(
        tmp_path / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001", type="Character", status="CANON",
        version="1.0.0",
    )

    context = CompilerContext(project_root=tmp_path)
    stage = LoadCanonStage(knowledge_root=tmp_path)

    assert stage._parallel is False

    stage.execute(context)
    assert len(context.loaded_canon) == 1


# v0.38.0 -- "Persistent Canon Caching": cache= threads through to
# CanonLoader.load(cache_path=...), computed from context.build_directory.

def test_load_canon_stage_cache_writes_to_build_directory(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "knowledge" / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0",
    )

    context = CompilerContext(
        project_root=tmp_path,
        source_directory=tmp_path,
        build_directory=tmp_path / "build",
    )
    LoadCanonStage(cache=True).execute(context)

    assert (tmp_path / "build" / ".forge-load-cache.json").is_file()
    assert len(context.loaded_canon) == 1


def test_load_canon_stage_cache_false_never_writes_a_cache_file(
    tmp_path: Path,
) -> None:
    write_entity(
        tmp_path / "knowledge" / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0",
    )

    context = CompilerContext(
        project_root=tmp_path,
        source_directory=tmp_path,
        build_directory=tmp_path / "build",
    )
    LoadCanonStage(cache=False).execute(context)

    assert not (tmp_path / "build" / ".forge-load-cache.json").exists()


def test_load_canon_stage_cache_true_without_a_build_directory_is_a_noop(
    tmp_path: Path,
) -> None:
    """cache=True with no context.build_directory (e.g. a stage run
    standalone, not through FoundationCompiler) must not crash --
    caching is simply skipped, same "nothing invented, nothing
    required" pattern every other optional-input path in this
    pipeline follows."""

    write_entity(
        tmp_path / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0",
    )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path, cache=True).execute(context)

    assert len(context.loaded_canon) == 1


# v0.42.0 -- "Stage Metrics": LoadCanonStage folds CanonLoader's
# last_load_metrics onto context.last_stage_metrics.


def test_load_canon_stage_reports_file_and_cache_metrics(tmp_path: Path) -> None:
    for name in ("a", "b", "c"):
        write_entity(
            tmp_path / "concepts" / name,
            id=f"NUM-CON-{name}", type="Concept", status="CANON",
            version="1.0.0",
        )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path).execute(context)

    metrics = context.last_stage_metrics
    assert metrics["files_discovered"] == 3
    assert metrics["files_read"] == 3
    assert metrics["cache_hits"] == 0
    assert metrics["cache_misses"] == 3
    assert metrics["cache_hit_rate"] == 0.0
    assert metrics["cache_invalidations"] == 0
    assert metrics["workers"] == 1
    assert metrics["execution_mode"] == "sequential"
    assert metrics["bytes_read"] > 0


def test_load_canon_stage_reports_parallel_execution_mode(tmp_path: Path) -> None:
    for name in ("a", "b", "c"):
        write_entity(
            tmp_path / "concepts" / name,
            id=f"NUM-CON-{name}", type="Concept", status="CANON",
            version="1.0.0",
        )

    context = CompilerContext(project_root=tmp_path)
    LoadCanonStage(knowledge_root=tmp_path, parallel=True).execute(context)

    assert context.last_stage_metrics["execution_mode"] == "parallel"
    assert context.last_stage_metrics["workers"] > 1


def test_load_canon_stage_reports_warm_cache_hits(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "knowledge" / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0",
    )

    context_cold = CompilerContext(
        project_root=tmp_path,
        source_directory=tmp_path,
        build_directory=tmp_path / "build",
    )
    LoadCanonStage(cache=True).execute(context_cold)
    assert context_cold.last_stage_metrics["cache_hits"] == 0
    assert context_cold.last_stage_metrics["cache_misses"] == 1

    context_warm = CompilerContext(
        project_root=tmp_path,
        source_directory=tmp_path,
        build_directory=tmp_path / "build",
    )
    LoadCanonStage(cache=True).execute(context_warm)
    assert context_warm.last_stage_metrics["cache_hits"] == 1
    assert context_warm.last_stage_metrics["cache_misses"] == 0
    assert context_warm.last_stage_metrics["cache_hit_rate"] == 1.0


def test_load_canon_stage_reports_cache_invalidations_when_content_changes(
    tmp_path: Path,
) -> None:
    entity_dir = tmp_path / "knowledge" / "concepts" / "a"
    write_entity(
        entity_dir,
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0",
    )

    build_directory = tmp_path / "build"

    context_first = CompilerContext(
        project_root=tmp_path, source_directory=tmp_path, build_directory=build_directory
    )
    LoadCanonStage(cache=True).execute(context_first)

    # Change the file's content -- its old hash is no longer used by
    # anything, so the next compile's fresh cache won't carry it
    # forward.
    write_entity(
        entity_dir,
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="2.0.0",
    )

    context_second = CompilerContext(
        project_root=tmp_path, source_directory=tmp_path, build_directory=build_directory
    )
    LoadCanonStage(cache=True).execute(context_second)

    assert context_second.last_stage_metrics["cache_invalidations"] == 1
    assert context_second.last_stage_metrics["cache_misses"] == 1
