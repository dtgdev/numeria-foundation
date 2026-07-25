from pathlib import Path

from numeria_forge.domain.canon import CanonLoader


def write_entity(path: Path, **fields) -> None:
    path.mkdir(parents=True, exist_ok=True)
    lines = [f"{key}: {value}" for key, value in fields.items()]
    (path / "entity.yaml").write_text("\n".join(lines), encoding="utf-8")


def test_loads_every_entity(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
    )

    write_entity(
        tmp_path / "concepts" / "NUM-CON-000001-derivative",
        id="NUM-CON-000001",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Derivative",
    )

    canon = CanonLoader().load(tmp_path)

    assert len(canon) == 2
    assert not canon.load_errors
    assert "NUM-CHR-000001" in canon
    assert canon.entities["NUM-CHR-000001"].type == "Character"
    assert len(canon.by_type("Concept")) == 1


def test_missing_knowledge_root_is_a_load_error(tmp_path: Path) -> None:
    canon = CanonLoader().load(tmp_path / "does-not-exist")

    assert len(canon) == 0
    assert len(canon.load_errors) == 1
    assert "does not exist" in canon.load_errors[0].message


def test_invalid_yaml_is_a_load_error_not_a_crash(tmp_path: Path) -> None:
    bad = tmp_path / "characters" / "broken"
    bad.mkdir(parents=True)
    (bad / "entity.yaml").write_text("id: [unterminated", encoding="utf-8")

    canon = CanonLoader().load(tmp_path)

    assert len(canon) == 0
    assert len(canon.load_errors) == 1
    assert "Invalid YAML" in canon.load_errors[0].message


def test_duplicate_id_is_a_load_error(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "characters" / "a",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
    )
    write_entity(
        tmp_path / "characters" / "b",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
    )

    canon = CanonLoader().load(tmp_path)

    assert len(canon) == 1
    assert len(canon.load_errors) == 1
    assert "Duplicate id" in canon.load_errors[0].message


def test_relationship_entities_are_detected_by_directory(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "relationships" / "NUM-REL-000001-a-features-b",
        id="NUM-REL-000001",
        type="FEATURES_CHARACTER",
        status="CANON",
        version="1.0.0",
    )

    canon = CanonLoader().load(tmp_path)
    entity = canon.entities["NUM-REL-000001"]

    assert entity.is_relationship is True
    assert canon.relationships() == (entity,)
    assert canon.non_relationships() == ()


# v0.37.0 -- "Parallel Compilation": `parallel=True` must produce
# exactly the same `Canon` a sequential load would -- read+parse work
# is threaded, but applying each result to `canon` (including the
# order-dependent duplicate-id check) always happens afterward, in a
# single-threaded loop over the same sorted path order `parallel=False`
# uses. These mirror the sequential tests above with `parallel=True`.

def test_loads_every_entity_in_parallel(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001", type="Character", status="CANON",
        version="1.0.0", name="Derivative",
    )
    write_entity(
        tmp_path / "concepts" / "NUM-CON-000001-derivative",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0", name="Derivative",
    )

    canon = CanonLoader().load(tmp_path, parallel=True)

    assert len(canon) == 2
    assert not canon.load_errors
    assert "NUM-CHR-000001" in canon
    assert canon.entities["NUM-CHR-000001"].type == "Character"
    assert len(canon.by_type("Concept")) == 1


def test_invalid_yaml_is_a_load_error_not_a_crash_in_parallel(
    tmp_path: Path,
) -> None:
    bad = tmp_path / "characters" / "broken"
    bad.mkdir(parents=True)
    (bad / "entity.yaml").write_text("id: [unterminated", encoding="utf-8")

    canon = CanonLoader().load(tmp_path, parallel=True)

    assert len(canon) == 0
    assert len(canon.load_errors) == 1
    assert "Invalid YAML" in canon.load_errors[0].message


def test_duplicate_id_winner_is_the_first_sorted_path_regardless_of_parallel(
    tmp_path: Path,
) -> None:
    """The merge step is always sequential in sorted-path order, so
    which file "wins" a duplicate id must be identical whether or not
    the read+parse phase was threaded."""

    write_entity(
        tmp_path / "characters" / "a",
        id="NUM-CHR-000001", type="Character", status="CANON",
        version="1.0.0",
    )
    write_entity(
        tmp_path / "characters" / "b",
        id="NUM-CHR-000001", type="Character", status="CANON",
        version="1.0.0",
    )

    canon_sequential = CanonLoader().load(tmp_path, parallel=False)
    canon_parallel = CanonLoader().load(tmp_path, parallel=True)

    winner_sequential = canon_sequential.entities["NUM-CHR-000001"].source_path
    winner_parallel = canon_parallel.entities["NUM-CHR-000001"].source_path
    assert winner_sequential == winner_parallel
    assert canon_sequential.load_errors[0].message == canon_parallel.load_errors[0].message


def test_many_duplicate_ids_resolve_identically_across_repeated_parallel_runs(
    tmp_path: Path,
) -> None:
    """Stress the actual race: several files racing to write the same
    id, run repeatedly, must always resolve to the sorted-first path
    -- proving the merge step's determinism isn't accidental."""

    for name in ("a", "b", "c", "d", "e"):
        write_entity(
            tmp_path / "characters" / name,
            id="NUM-CHR-000001", type="Character", status="CANON",
            version="1.0.0",
        )

    expected_winner = tmp_path / "characters" / "a" / "entity.yaml"

    for _ in range(20):
        canon = CanonLoader().load(tmp_path, parallel=True, max_workers=8)
        assert canon.entities["NUM-CHR-000001"].source_path == expected_winner
        assert len(canon.load_errors) == 4


def test_parallel_and_sequential_produce_identical_canon_on_a_larger_set(
    tmp_path: Path,
) -> None:
    for i in range(1, 21):
        write_entity(
            tmp_path / "concepts" / f"c{i}",
            id=f"NUM-CON-{i:06d}", type="Concept", status="CANON",
            version="1.0.0", name=f"Concept {i}",
        )

    canon_sequential = CanonLoader().load(tmp_path, parallel=False)
    canon_parallel = CanonLoader().load(tmp_path, parallel=True, max_workers=4)

    assert set(canon_sequential.entities) == set(canon_parallel.entities)
    for entity_id, entity in canon_sequential.entities.items():
        assert canon_parallel.entities[entity_id].data == entity.data
        assert canon_parallel.entities[entity_id].source_path == entity.source_path


def test_a_single_file_takes_the_sequential_path_even_when_parallel_is_true(
    tmp_path: Path,
) -> None:
    """`parallel=True` with 0 or 1 files never spins up a thread pool
    (see `load()`'s `len(paths) > 1` guard) -- a cheap, deliberate
    optimization, not a correctness requirement, but worth pinning
    down since it's a distinct code path."""

    write_entity(
        tmp_path / "concepts" / "only",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0",
    )

    canon = CanonLoader().load(tmp_path, parallel=True)

    assert len(canon) == 1
    assert "NUM-CON-000001" in canon


# v0.38.0 -- "Persistent Canon Caching": cache_path= skips re-parsing
# any file whose exact byte content was already parsed in a previous
# call. Every file's raw bytes are still always read and hashed --
# only the UTF-8 decode + YAML parse is skipped on a hit.

def test_cache_miss_on_first_load_still_parses_correctly(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0", name="First",
    )
    cache_path = tmp_path / "build" / ".forge-load-cache.json"

    canon = CanonLoader().load(tmp_path, cache_path=cache_path)

    assert len(canon) == 1
    assert canon.entities["NUM-CON-000001"].data["name"] == "First"
    assert cache_path.is_file()


def test_warm_cache_produces_identical_canon_to_cold(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0", name="Unchanged",
    )
    cache_path = tmp_path / "build" / ".forge-load-cache.json"
    loader = CanonLoader()

    canon_cold = loader.load(tmp_path, cache_path=cache_path)
    canon_warm = loader.load(tmp_path, cache_path=cache_path)

    assert canon_cold.entities["NUM-CON-000001"].data == (
        canon_warm.entities["NUM-CON-000001"].data
    )
    assert not canon_warm.load_errors


def test_cache_hit_data_is_not_the_same_object_as_the_cached_copy(
    tmp_path: Path,
) -> None:
    """A cache hit must return its own independent dict, not an alias
    of the cached one -- otherwise a future in-place mutation anywhere
    downstream could silently corrupt the persisted cache."""

    write_entity(
        tmp_path / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0",
    )
    cache_path = tmp_path / "build" / ".forge-load-cache.json"
    loader = CanonLoader()

    canon1 = loader.load(tmp_path, cache_path=cache_path)
    canon2 = loader.load(tmp_path, cache_path=cache_path)

    assert canon1.entities["NUM-CON-000001"].data == (
        canon2.entities["NUM-CON-000001"].data
    )
    assert canon1.entities["NUM-CON-000001"].data is not (
        canon2.entities["NUM-CON-000001"].data
    )


def test_changing_file_content_invalidates_the_cache(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0", name="Before",
    )
    cache_path = tmp_path / "build" / ".forge-load-cache.json"
    loader = CanonLoader()

    loader.load(tmp_path, cache_path=cache_path)

    write_entity(
        tmp_path / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0", name="After",
    )

    canon = loader.load(tmp_path, cache_path=cache_path)

    assert canon.entities["NUM-CON-000001"].data["name"] == "After"


def test_cache_is_self_pruning_after_a_file_is_removed(tmp_path: Path) -> None:
    """A hash that's no longer backed by any current file must not
    survive into the next saved cache -- otherwise the cache file
    would grow forever across a long-lived project."""

    import json

    write_entity(
        tmp_path / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0",
    )
    cache_path = tmp_path / "build" / ".forge-load-cache.json"
    loader = CanonLoader()

    loader.load(tmp_path, cache_path=cache_path)
    first_entries = json.loads(cache_path.read_text())["entries"]
    assert len(first_entries) == 1

    import shutil
    shutil.rmtree(tmp_path / "concepts" / "a")

    loader.load(tmp_path, cache_path=cache_path)
    second_entries = json.loads(cache_path.read_text())["entries"]
    assert second_entries == {}


def test_corrupt_cache_file_falls_back_to_a_fresh_parse(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0", name="Fine",
    )
    cache_path = tmp_path / "build" / ".forge-load-cache.json"
    cache_path.parent.mkdir(parents=True)
    cache_path.write_text("{not valid json at all", encoding="utf-8")

    canon = CanonLoader().load(tmp_path, cache_path=cache_path)

    assert len(canon) == 1
    assert canon.entities["NUM-CON-000001"].data["name"] == "Fine"


def test_no_cache_path_never_reads_or_writes_a_cache_file(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "concepts" / "a",
        id="NUM-CON-000001", type="Concept", status="CANON",
        version="1.0.0",
    )

    canon = CanonLoader().load(tmp_path)

    assert len(canon) == 1
    assert not (tmp_path / "build" / ".forge-load-cache.json").exists()


def test_cache_and_parallel_compose_without_conflict(tmp_path: Path) -> None:
    for i in range(1, 11):
        write_entity(
            tmp_path / "concepts" / f"c{i}",
            id=f"NUM-CON-{i:06d}", type="Concept", status="CANON",
            version="1.0.0", name=f"Concept {i}",
        )
    cache_path = tmp_path / "build" / ".forge-load-cache.json"
    loader = CanonLoader()

    canon_cold = loader.load(tmp_path, cache_path=cache_path, parallel=True)
    canon_warm = loader.load(tmp_path, cache_path=cache_path, parallel=True)

    assert set(canon_cold.entities) == set(canon_warm.entities)
    for entity_id in canon_cold.entities:
        assert canon_cold.entities[entity_id].data == (
            canon_warm.entities[entity_id].data
        )


def test_content_hash_is_populated_even_without_caching(tmp_path: Path) -> None:
    """v0.40.0 -- "Hash Unification": `CanonLoader` has hashed every
    file unconditionally since v0.37.0/v0.38.0 (for cache lookups);
    that hash should reach `CanonEntity.content_hash` regardless of
    whether `cache_path=` is even passed."""

    import hashlib

    write_entity(
        tmp_path / "concepts" / "NUM-CON-000001-derivative",
        id="NUM-CON-000001",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Derivative",
    )

    canon = CanonLoader().load(tmp_path)  # no cache_path

    entity = canon.entities["NUM-CON-000001"]
    expected = hashlib.sha256(entity.source_path.read_bytes()).hexdigest()

    assert entity.content_hash == expected


def test_content_hash_matches_on_a_cache_hit(tmp_path: Path) -> None:
    """A cache-hit entity's `content_hash` must still be the real
    hash of its own bytes -- not, say, left over from whichever file
    first populated that cache entry."""

    write_entity(
        tmp_path / "concepts" / "NUM-CON-000001-derivative",
        id="NUM-CON-000001",
        type="Concept",
        status="CANON",
        version="1.0.0",
        name="Derivative",
    )

    cache_path = tmp_path / "build" / ".forge-load-cache.json"

    first = CanonLoader().load(tmp_path, cache_path=cache_path)
    second = CanonLoader().load(tmp_path, cache_path=cache_path)  # warm cache

    first_hash = first.entities["NUM-CON-000001"].content_hash
    second_hash = second.entities["NUM-CON-000001"].content_hash

    assert first_hash is not None
    assert first_hash == second_hash
