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
