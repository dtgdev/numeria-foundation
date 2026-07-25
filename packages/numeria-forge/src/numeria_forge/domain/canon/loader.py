"""Load every `entity.yaml` beneath a knowledge root into a Canon."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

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
    ) -> Canon:
        """Load every `entity.yaml` under `knowledge_root`.

        `parallel` (v0.37.0 -- "Parallel Compilation") only changes
        *how* each file's read+parse work is scheduled -- never what
        ends up in the returned `Canon`. Read+parse
        (`_read_and_parse`) is a pure function of one path: no shared
        state, safe to run across threads in any order. Applying each
        result to `canon` (`_merge`) always happens afterward, in a
        single-threaded loop over the *same* `sorted()` path order
        `parallel=False` already used -- including the duplicate-id
        check, which is inherently order-dependent (the first path in
        sorted order wins; a later one with the same id is the
        "duplicate"). Compiler Law #1 holds regardless of how many
        threads ran, or which finished first, because the order that
        actually matters -- the merge order -- was never threaded.

        Real-world payoff is in the read+parse phase specifically:
        every file's disk read and YAML parse (this project's proven
        dominant per-compile cost at scale -- see
        `docs/architecture/PARALLEL_COMPILATION.md`) is independent of
        every other file's, so a `ThreadPoolExecutor` gets real
        wall-clock benefit from it (disk I/O releases the GIL; PyYAML's
        C-accelerated parser, when available, does too) without any of
        multiprocessing's pickling/IPC complexity -- nothing here needs
        to cross a process boundary.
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

        paths = sorted(knowledge_root.rglob(self.ENTITY_FILENAME))

        if parallel and len(paths) > 1:
            # `Executor.map` returns results in the *input* order
            # (`paths`' order), not completion order -- exactly the
            # guarantee `_merge`'s sequential, order-dependent pass
            # below relies on.
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                results = list(executor.map(self._read_and_parse, paths))
        else:
            results = [self._read_and_parse(path) for path in paths]

        for result in results:
            self._merge(result, canon)

        return canon

    def _read_and_parse(self, path: Path) -> CanonEntity | CanonLoadError:
        """Read and parse one `entity.yaml`, returning either a
        `CanonEntity` or a `CanonLoadError` -- never touches a
        `Canon`, so it's safe to call from any thread. Does *not*
        check for duplicate ids: that requires knowing what's already
        been merged, which only the sequential `_merge` step can know
        in a way that's independent of scheduling order."""

        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            return CanonLoadError(
                path=path,
                message=f"Could not read file: {exc}",
                code=CanonLoadErrorCode.READ_ERROR,
            )

        try:
            data = yaml.load(raw, Loader=_YAML_LOADER)
        except yaml.YAMLError as exc:
            return CanonLoadError(
                path=path,
                message=f"Invalid YAML: {exc}",
                code=CanonLoadErrorCode.PARSE_ERROR,
            )

        if not isinstance(data, dict):
            return CanonLoadError(
                path=path,
                message="Entity root must be a mapping",
                code=CanonLoadErrorCode.INVALID_SHAPE,
            )

        entity_id = data.get("id")
        entity_type = data.get("type")

        if not entity_id:
            return CanonLoadError(
                path=path,
                message="Entity is missing 'id'",
                code=CanonLoadErrorCode.MISSING_ID,
            )

        if not entity_type:
            return CanonLoadError(
                path=path,
                message="Entity is missing 'type'",
                code=CanonLoadErrorCode.MISSING_TYPE,
            )

        return CanonEntity(
            id=entity_id,
            type=entity_type,
            source_path=path,
            data=data,
        )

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
