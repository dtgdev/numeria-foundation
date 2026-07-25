"""Persisted, content-hash-keyed cache of parsed `entity.yaml` data
(v0.38.0 -- "Persistent Canon Caching").

v0.37.0's own benchmark established that PyYAML parsing (not disk I/O)
is the dominant per-file cost of a compile, and that a thread pool
gets no reliable benefit from overlapping that CPU-bound work. This
module attacks the same cost from the other direction: don't
re-*parse* a file at all if its exact byte content was already parsed
in some *previous* compile.

Keyed by SHA-256 of the file's raw bytes -- not by path. Two files
with byte-identical content (or the same file, unchanged, across
compiles) share one cache entry; a renamed or moved file with
unchanged content still hits the cache under its new path, since the
key never mentions the path at all. This is the same hash semantics
`numeria_forge.compiler.incremental._hash_entity` already established
("the most faithful 'did this change' signal, since it reflects the
actual bytes on disk") -- deliberately, so a future version could
unify the two call sites into a single read+hash instead of two (see
`docs/architecture/LOAD_CACHE.md`'s "What's deferred").

Self-pruning by construction: each compile persists a *fresh* cache
containing only the hashes it actually encountered this run (whether
served from the previous cache or freshly parsed) -- never a running
accumulation of every hash ever seen. A file that's renamed, edited,
or deleted simply stops contributing its old hash to next run's saved
cache; nothing needs to explicitly notice or clean up an "orphaned"
entry.

Only successful parses are cached -- never a `CanonLoadError`. Error
cases (bad YAML, wrong shape, ...) are rare, cheap to re-detect, and
caching an error state usefully would mean caching stale filesystem
error text, which isn't worth the complexity.
"""

from __future__ import annotations

import json
from pathlib import Path

#: Persisted alongside `context.build_directory`, same reasoning as
#: `numeria_forge.compiler.incremental.STATE_FILENAME`: tying the
#: cache's location to `build/` means wiping `build/` (a deliberate
#: "give me a clean rebuild") also wipes the cache.
LOAD_CACHE_FILENAME = ".forge-load-cache.json"

LOAD_CACHE_SCHEMA = "numeria.load-cache.v1"


def load_cache(path: Path) -> dict[str, dict]:
    """The previous compile's cache: `{content_hash: parsed_data}`, or
    an empty dict if there isn't one -- missing file, unreadable,
    malformed JSON, or an unrecognized schema. Fail-open, matching
    every other "missing optional input" pattern in this pipeline
    (`numeria_forge.compiler.incremental.load_state`, missing
    ontology, missing grade-band catalog, ...): a caller that can't
    load a cache just parses everything fresh, rather than failing the
    build over a cache file. Unlike `IncrementalState`, this cache
    carries no `forge_version` gate -- a cached entry is just "what
    `yaml.load()` returned for these exact bytes," a fact about PyYAML
    and the file content, not about `numeria_forge`'s own version, so
    there's nothing here that a compiler upgrade could invalidate.
    """

    if not path.is_file():
        return {}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}

    if not isinstance(data, dict) or data.get("schema") != LOAD_CACHE_SCHEMA:
        return {}

    entries = data.get("entries")

    if not isinstance(entries, dict):
        return {}

    return entries


def save_cache(path: Path, entries: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {"schema": LOAD_CACHE_SCHEMA, "entries": entries},
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
