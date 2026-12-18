"""Load every `entity.yaml` beneath a knowledge root into a Canon."""

from __future__ import annotations

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

import yaml

from numeria_forge.domain.canon.load_cache import load_cache, save_cache
from numeria_forge.domain.canon.canon import (
    Canon,
    CanonLoadError,
    CanonLoadErrorCode,
)
from numeria_forge.domain.canon.entity import CanonEntity

#: v0.37.0 -- "Parallel Compilation". `yaml.safe_load()` always uses
#: the pure-Python `SafeLoader`, even when PyYAML's C-accelerated
#: `CSafeLoader` (a behaviorally-identical binding over libyaml) is
#: available -- confirmed empirically against every real entity.yaml
#: in this repository (0 mismatches across 123 files) before relying
#: on it here. Chosen once at import time, used by both the
#: sequential and parallel code paths identically, so `parallel=`
#: never changes *what* gets parsed, only how the work is scheduled.
#: `CSafeLoader` releases the GIL during its C-level parse (pure-Python
#: `SafeLoader` never does), which is what actually lets a thread pool
#: get real multi-core benefit from this stage's CPU-bound work, not
#: just from waiting on disk reads. Falls back to the pure-Python
#: loader when libyaml isn't installed (not every environment has it)
#: -- correctness never depends on which one is used, only speed.
try:
    _YAML_LOADER: type = yaml.CSafeLoader
except AttributeError:  # pragma: no cover -- environment without libyaml
    _YAML_LOADER = yaml.SafeLoader


class CanonLoader:
    """Walk a knowledge root and load every entity into a :class:`Canon`.

    Unlike the original ``scripts/validate_*.py``, a single bad file never
    aborts the whole load or crashes with a raw traceback: read/parse
    failures are recorded as :class:`CanonLoadError` entries on the
    returned ``Canon`` so validators (or callers) can report them as
    proper diagnostics.
    """

    ENTITY_FILENAME = "entity.yaml"

    def __init__(self) -> None:
        # v0.42.0 -- "Stage Metrics". Populated at the end of every
        # `load()` call; empty before the first one. A plain instance
        # attribute, not part of `load()`'s return value -- see
        # `load()`'s own note on why (keeping `load()` -> `Canon`
        # unchanged for every existing caller).
        self.last_load_metrics: dict[str, int | float | str] = {}

    def load(
        self,
        knowledge_root: Path,
        *,
        parallel: bool = False,
        max_workers: int | None = None,
        cache_path: Path | None = None,
    ) -> Canon:
        """Load the Canon under the shared read lock (canon-write-integrity
        §5.2.4), so a reader never sees half of a multi-file write. Roots
        without a ledger folder have no writers to wait for."""

        from numeria_forge.integrity.lock import canon_read_lock

        root = Path(knowledge_root)
        with canon_read_lock(root.parent, canon_name=root.name):
            return self._load_unlocked(
                knowledge_root,
                parallel=parallel,
                max_workers=max_workers,
                cache_path=cache_path,
            )

    def _load_unlocked(
        self,
        knowledge_root: Path,
        *,
        parallel: bool = False,
        max_workers: int | None = None,
        cache_path: Path | None = None,
    ) -> Canon:
        """Load every `entity.yaml` under `knowledge_root`.

        `parallel` (v0.37.0 -- "Parallel Compilation") only changes
        *how* each file's read+parse work is scheduled -- never what
        ends up in the returned `Canon`. Read+parse
        (`_read_and_parse`) is a pure function of one path (plus a
        read-only previous cache, see below): no shared state, safe to
        run across threads in any order. Applying each result to
        `canon` (`_merge`) always happens afterward, in a
        single-threaded loop over the *same* `sorted()` path order
        `parallel=False` already used -- including the duplicate-id
        check, which is inherently order-dependent (the first path in
        sorted order wins; a later one with the same id is the
        "duplicate"). Compiler Law #1 holds regardless of how many
        threads ran, or which finished first, because the order that
        actually matters -- the merge order -- was never threaded.

        `cache_path` (v0.38.0 -- "Persistent Canon Caching"), when
        given, loads a previous compile's `{content_hash: parsed_data}`
        cache (`numeria_forge.domain.canon.load_cache`) and skips YAML
        parsing entirely for any file whose exact byte content was
        already parsed in some previous compile -- reusing the cached
        dict instead. A fresh cache (only entries actually seen this
        run -- self-pruning, see `load_cache`'s module docstring) is
        written back to `cache_path` after loading, regardless of
        whether one existed before. `None` (the default) disables
        caching entirely -- no file is read or written beyond
        `knowledge_root` itself.

        Every file's raw bytes are always read and hashed, cache or
        not -- there's no cheaper, still-correct way to know a file is
        unchanged than looking at its actual current content (an
        mtime-only check would risk serving stale data after a
        same-second edit or a checkout that doesn't preserve mtimes,
        which Compiler Law #1 doesn't allow). What the cache saves is
        strictly the UTF-8 decode and YAML parse of that content, not
        the read.
        """

        canon = Canon(root=knowledge_root)

        if not knowledge_root.is_dir():
            canon.load_errors.append(
                CanonLoadError(
                    path=knowledge_root,
                    message=f"Knowledge root does not exist: {knowledge_root}",
                    code=CanonLoadErrorCode.MISSING_ROOT,
                )
            )
            return canon

        previous_cache = load_cache(cache_path) if cache_path is not None else {}

        paths = sorted(knowledge_root.rglob(self.ENTITY_FILENAME))

        def _work(
            path: Path,
        ) -> tuple[CanonEntity | CanonLoadError, tuple[str, dict] | None, int]:
            return self._read_and_parse(path, previous_cache)

        use_parallel = parallel and len(paths) > 1

        if use_parallel:
            # `Executor.map` returns results in the *input* order
            # (`paths`' order), not completion order -- exactly the
            # guarantee `_merge`'s sequential, order-dependent pass
            # below relies on. `previous_cache` is only ever read from
            # inside `_read_and_parse`, never written to -- safe to
            # share across threads with no locking.
            actual_workers = (
                max_workers
                if max_workers is not None
                # Mirrors `ThreadPoolExecutor`'s own default formula
                # (`min(32, (os.cpu_count() or 1) + 4)`) so a caller
                # reading `workers` from `last_load_metrics` sees the
                # thread count that was actually used, not `None`.
                else min(32, (os.cpu_count() or 1) + 4)
            )
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                results = list(executor.map(_work, paths))
        else:
            actual_workers = 1
            results = [_work(path) for path in paths]

        fresh_cache: dict[str, dict] = {}
        cache_hits = 0
        cache_misses = 0
        bytes_read = 0

        for result, cache_entry, byte_count in results:
            self._merge(result, canon)
            bytes_read += byte_count
            if cache_entry is not None:
                content_hash, data = cache_entry
                fresh_cache[content_hash] = data
                if content_hash in previous_cache:
                    cache_hits += 1
                else:
                    cache_misses += 1

        if cache_path is not None:
            save_cache(cache_path, fresh_cache)

        # v0.42.0 -- "Stage Metrics". `LoadCanonStage` reads this
        # right after calling `load()` and folds it into
        # `context.last_stage_metrics` -- kept as a plain instance
        # attribute rather than changing `load()`'s own return type
        # (still just `Canon`, unchanged since before this version),
        # so nothing that already calls `load()` for its `Canon` alone
        # needs to change. Files whose read failed (a `CanonLoadError`
        # with no bytes to hash) contribute to neither `cache_hits`
        # nor `cache_misses` -- there was nothing to look up.
        # `cache_invalidations`: entries the *previous* cache had that
        # this run's fresh cache no longer carries forward -- content
        # that changed, was renamed away from, or was removed
        # entirely since the last `cache=True` compile. Always 0 when
        # `cache_path` is None (nothing was ever loaded to invalidate).
        cache_invalidations = (
            len(previous_cache.keys() - fresh_cache.keys())
            if cache_path is not None
            else 0
        )
        files_discovered = len(paths)

        self.last_load_metrics = {
            "files_discovered": files_discovered,
            # Every file's raw bytes are always read (cache hit or
            # not -- see this method's docstring), so this is always
            # equal to files_discovered; reported explicitly anyway
            # since "how many files did this compile actually touch"
            # is the more useful framing for a metrics reader than
            # making them infer it equals files_discovered.
            "files_read": files_discovered,
            "cache_hits": cache_hits,
            "cache_misses": cache_misses,
            "cache_hit_rate": (
                cache_hits / files_discovered if files_discovered else 0.0
            ),
            "cache_invalidations": cache_invalidations,
            "workers": actual_workers,
            "execution_mode": "parallel" if use_parallel else "sequential",
            "bytes_read": bytes_read,
        }

        return canon

    def _read_and_parse(
        self, path: Path, previous_cache: dict[str, dict]
    ) -> tuple[CanonEntity | CanonLoadError, tuple[str, dict] | None, int]:
        """Read and parse one `entity.yaml`, returning the usual
        `CanonEntity | CanonLoadError` result, plus, on a successful
        parse, `(content_hash, data)` for the caller to fold into this
        run's fresh cache (`None` for every other outcome -- a read
        failure has no bytes to hash, and error results are never
        cached at all, see `load_cache`'s module docstring), plus (v0.42.0
        -- "Stage Metrics") the number of raw bytes read (`0` when the
        read itself failed -- there's nothing to count). Never touches
        a `Canon`, and `previous_cache` is only ever read, not
        written -- safe to call from any thread. Does *not* check for
        duplicate ids: that requires knowing what's already been
        merged, which only the sequential `_merge` step can know in a
        way that's independent of scheduling order."""

        try:
            raw = path.read_bytes()
        except OSError as exc:
            return (
                CanonLoadError(
                    path=path,
                    message=f"Could not read file: {exc}",
                    code=CanonLoadErrorCode.READ_ERROR,
                ),
                None,
                0,
            )

        byte_count = len(raw)
        content_hash = hashlib.sha256(raw).hexdigest()
        cached_data = previous_cache.get(content_hash)

        if cached_data is not None:
            # Deep-copied, deliberately: without this, two files with
            # byte-identical content (or the same file reused across
            # runs) would end up with `CanonEntity.data` objects that
            # are the *same* dict in memory, not just equal. Nothing
            # in this codebase mutates `CanonEntity.data` today (it's
            # `frozen=True` and treated read-only everywhere, checked
            # via grep before relying on this), but a cache shouldn't
            # depend on that staying true forever to be safe -- a
            # fresh parse always produces its own independent dict, so
            # a cache hit does too.
            data = deepcopy(cached_data)
        else:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                # v0.38.0: `read_bytes()` never raises this on its own
                # (unlike the `read_text()` this replaced) -- decoding
                # is now an explicit step this loader controls, so a
                # non-UTF-8 file is now caught here as a proper
                # CanonLoadError instead of propagating as an unhandled
                # exception. An incidental correctness fix surfaced by
                # this version's restructuring, not this version's
                # actual goal -- see docs/architecture/LOAD_CACHE.md.
                return (
                    CanonLoadError(
                        path=path,
                        message=f"Could not read file: {exc}",
                        code=CanonLoadErrorCode.READ_ERROR,
                    ),
                    None,
                    byte_count,
                )

            try:
                data = yaml.load(text, Loader=_YAML_LOADER)
            except yaml.YAMLError as exc:
                return (
                    CanonLoadError(
                        path=path,
                        message=f"Invalid YAML: {exc}",
                        code=CanonLoadErrorCode.PARSE_ERROR,
                    ),
                    None,
                    byte_count,
                )

        if not isinstance(data, dict):
            return (
                CanonLoadError(
                    path=path,
                    message="Entity root must be a mapping",
                    code=CanonLoadErrorCode.INVALID_SHAPE,
                ),
                None,
                byte_count,
            )

        entity_id = data.get("id")
        entity_type = data.get("type")

        if not entity_id:
            return (
                CanonLoadError(
                    path=path,
                    message="Entity is missing 'id'",
                    code=CanonLoadErrorCode.MISSING_ID,
                ),
                None,
                byte_count,
            )

        if not entity_type:
            return (
                CanonLoadError(
                    path=path,
                    message="Entity is missing 'type'",
                    code=CanonLoadErrorCode.MISSING_TYPE,
                ),
                None,
                byte_count,
            )

        entity = CanonEntity(
            id=entity_id,
            type=entity_type,
            source_path=path,
            data=data,
            # v0.40.0 -- "Hash Unification". This hash was already
            # computed above (cache hit or not -- see this method's
            # docstring), so it's carried onto the entity rather than
            # discarded once the cache lookup/write is done, letting
            # `numeria_forge.compiler.incremental` reuse it instead of
            # re-reading and re-hashing the same file a second time.
            content_hash=content_hash,
        )

        return entity, (content_hash, data), byte_count

    def _merge(self, result: CanonEntity | CanonLoadError, canon: Canon) -> None:
        """Apply one `_read_and_parse` result to `canon`. Always
        called in sorted-path order, one at a time -- this is the only
        step that mutates `canon`, and the only step whose order
        affects the outcome (the duplicate-id check below)."""

        if isinstance(result, CanonLoadError):
            canon.load_errors.append(result)
            return

        entity = result

        if entity.id in canon.entities:
            existing = canon.entities[entity.id]
            canon.load_errors.append(
                CanonLoadError(
                    path=entity.source_path,
                    message=(
                        f"Duplicate id '{entity.id}'; already used by "
                        f"{existing.source_path}"
                    ),
                    code=CanonLoadErrorCode.DUPLICATE_ID,
                )
            )
            return

        canon.entities[entity.id] = entity
