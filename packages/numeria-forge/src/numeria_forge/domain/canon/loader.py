"""Load every `entity.yaml` beneath a knowledge root into a Canon."""

from __future__ import annotations

import hashlib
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

    def load(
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

        def _work(path: Path) -> tuple[CanonEntity | CanonLoadError, tuple[str, dict] | None]:
            return self._read_and_parse(path, previous_cache)

        if parallel and len(paths) > 1:
            # `Executor.map` returns results in the *input* order
            # (`paths`' order), not completion order -- exactly the
            # guarantee `_merge`'s sequential, order-dependent pass
            # below relies on. `previous_cache` is only ever read from
            # inside `_read_and_parse`, never written to -- safe to
            # share across threads with no locking.
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                results = list(executor.map(_work, paths))
        else:
            results = [_work(path) for path in paths]

        fresh_cache: dict[str, dict] = {}

        for result, cache_entry in results:
            self._merge(result, canon)
            if cache_entry is not None:
                content_hash, data = cache_entry
                fresh_cache[content_hash] = data

        if cache_path is not None:
            save_cache(cache_path, fresh_cache)

        return canon

    def _read_and_parse(
        self, path: Path, previous_cache: dict[str, dict]
    ) -> tuple[CanonEntity | CanonLoadError, tuple[str, dict] | None]:
        """Read and parse one `entity.yaml`, returning the usual
        `CanonEntity | CanonLoadError` result plus, on a successful
        parse, `(content_hash, data)` for the caller to fold into this
        run's fresh cache (`None` for every other outcome -- a read
        failure has no bytes to hash, and error results are never
        cached at all, see `load_cache`'s module docstring). Never
        touches a `Canon`, and `previous_cache` is only ever read, not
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
            )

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
                )

        if not isinstance(data, dict):
            return (
                CanonLoadError(
                    path=path,
                    message="Entity root must be a mapping",
                    code=CanonLoadErrorCode.INVALID_SHAPE,
                ),
                None,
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
            )

        if not entity_type:
            return (
                CanonLoadError(
                    path=path,
                    message="Entity is missing 'type'",
                    code=CanonLoadErrorCode.MISSING_TYPE,
                ),
                None,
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

        return entity, (content_hash, data)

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
