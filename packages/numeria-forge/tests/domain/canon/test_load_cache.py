from pathlib import Path

from numeria_forge.domain.canon.load_cache import (
    LOAD_CACHE_SCHEMA,
    load_cache,
    save_cache,
)


def test_load_cache_missing_file_returns_empty(tmp_path: Path) -> None:
    assert load_cache(tmp_path / "does-not-exist.json") == {}


def test_save_then_load_round_trips(tmp_path: Path) -> None:
    cache_path = tmp_path / ".forge-load-cache.json"
    entries = {"abc123": {"id": "NUM-CON-000001", "type": "Concept"}}

    save_cache(cache_path, entries)
    loaded = load_cache(cache_path)

    assert loaded == entries


def test_save_creates_parent_directories(tmp_path: Path) -> None:
    cache_path = tmp_path / "build" / ".forge-load-cache.json"

    save_cache(cache_path, {})

    assert cache_path.is_file()


def test_load_writes_schema_key(tmp_path: Path) -> None:
    cache_path = tmp_path / ".forge-load-cache.json"
    save_cache(cache_path, {})

    import json

    raw = json.loads(cache_path.read_text())
    assert raw["schema"] == LOAD_CACHE_SCHEMA


def test_load_malformed_json_returns_empty(tmp_path: Path) -> None:
    cache_path = tmp_path / ".forge-load-cache.json"
    cache_path.write_text("{not valid json", encoding="utf-8")

    assert load_cache(cache_path) == {}


def test_load_wrong_schema_returns_empty(tmp_path: Path) -> None:
    cache_path = tmp_path / ".forge-load-cache.json"
    cache_path.write_text(
        '{"schema": "some.other.schema", "entries": {"x": {}}}', encoding="utf-8"
    )

    assert load_cache(cache_path) == {}


def test_load_non_dict_entries_returns_empty(tmp_path: Path) -> None:
    cache_path = tmp_path / ".forge-load-cache.json"
    cache_path.write_text(
        f'{{"schema": "{LOAD_CACHE_SCHEMA}", "entries": "not-a-dict"}}',
        encoding="utf-8",
    )

    assert load_cache(cache_path) == {}


def test_load_non_dict_top_level_returns_empty(tmp_path: Path) -> None:
    cache_path = tmp_path / ".forge-load-cache.json"
    cache_path.write_text("[1, 2, 3]", encoding="utf-8")

    assert load_cache(cache_path) == {}


def test_save_is_deterministic_key_order(tmp_path: Path) -> None:
    """`sort_keys=True` -- two saves of the same logical content
    produce byte-identical files, matching Compiler Law #1 discipline
    for every other persisted state file in this pipeline."""

    cache_path_a = tmp_path / "a" / ".forge-load-cache.json"
    cache_path_b = tmp_path / "b" / ".forge-load-cache.json"
    entries = {"zzz": {"id": "z"}, "aaa": {"id": "a"}}

    save_cache(cache_path_a, entries)
    save_cache(cache_path_b, entries)

    assert cache_path_a.read_text() == cache_path_b.read_text()
