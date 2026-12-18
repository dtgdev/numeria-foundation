"""All-or-nothing Canon writes with central ID allocation (§4.4, §5).

Usage::

    with CanonWrite(knowledge_root) as write:
        character_id = write.allocate_for_type("Character")
        relationship_id = write.allocate_for_type("Relationship")
        write.create_file(character_path, character_yaml)
        write.create_file(relationship_path, relationship_yaml)
    # On leaving the block without an exception, the proposed change is
    # validated, the IDs are reserved in the ledger, and every file is
    # written; if anything fails, no Canon file is left changed.

The exclusive Canon lock is held for the whole block, so allocation,
validation and writing are one serialized operation across processes.
"""

from __future__ import annotations

import contextlib
import contextvars
import os
import secrets
import shutil
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from numeria_forge.integrity.ids import DEFAULT_ID_PREFIX, format_id, namespace_for_type, parse_id
from numeria_forge.integrity.baseline import BaselineEntry, baseline_relative_path, parse_baseline
from numeria_forge.integrity.index import build_index
from numeria_forge.integrity.ledger import (
    Ledger,
    LedgerError,
    Reservation,
    append_reservations,
    integrity_directory,
    ledger_path,
    read_ledger,
    write_ledger_atomically,
)
from numeria_forge.integrity.lock import DEFAULT_TIMEOUT_SECONDS, canon_write_lock
from numeria_forge.integrity.snapshot import DictSnapshot, WorkingTreeSnapshot
from numeria_forge.integrity.validator import (
    BASELINE_STALE,
    BLOCKING,
    INFO,
    Finding,
    ledger_relative_path,
    validate,
)

AUTO_SEED_EVENT = "auto-seed-temporary-root"

_ACTIVE_WRITE: contextvars.ContextVar["CanonWrite | None"] = contextvars.ContextVar(
    "numeria_active_canon_write", default=None
)


class CanonWriteRequired(RuntimeError):
    """A Canon write helper was called outside a ``CanonWrite`` block."""


def active_write(knowledge_root: Path) -> "CanonWrite":
    """The ``CanonWrite`` open for ``knowledge_root`` in this context.

    Shared write helpers (``next_entity_id``, ``write_entity`` and the
    like) call this, so every allocation and write in one operation goes
    through one locked, validated, all-or-nothing transaction.
    """

    write = _ACTIVE_WRITE.get()
    if write is None:
        raise CanonWriteRequired(
            "Canon writes must run inside `with CanonWrite(knowledge_root):` "
            "(canon-write-integrity)."
        )
    if write.knowledge_root.resolve() != Path(knowledge_root).resolve():
        raise CanonWriteRequired(
            f"The open CanonWrite is for {write.knowledge_root}, not {knowledge_root}."
        )
    return write


def _baseline_entries(snapshot: WorkingTreeSnapshot, canon_name: str) -> list[BaselineEntry]:
    content = snapshot.get(baseline_relative_path(canon_name))
    if not isinstance(content, bytes):
        return []
    return parse_baseline(content.decode("utf-8", errors="replace")).entries


class CanonWriteRejected(Exception):
    """The proposed write would break Canon integrity; nothing was written."""

    def __init__(self, message: str, findings: list[Finding] | None = None) -> None:
        super().__init__(message)
        self.findings = findings or []


def _is_temporary_root(path: Path) -> bool:
    try:
        resolved = path.resolve()
        temp = Path(tempfile.gettempdir()).resolve()
    except OSError:
        return False
    return resolved == temp or temp in resolved.parents


def _new_event() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"alloc-{stamp}-{secrets.token_hex(4)}"


@dataclass
class _Change:
    kind: str  # "create" | "update" | "remove-tree"
    path: Path
    content: bytes | None = None
    expected: bytes | None = None


class CanonWrite:
    def __init__(
        self,
        knowledge_root: Path,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        id_prefix: str = DEFAULT_ID_PREFIX,
    ) -> None:
        self.knowledge_root = Path(knowledge_root)
        self.repository_root = self.knowledge_root.parent
        self.canon_name = self.knowledge_root.name
        self.timeout = timeout
        self.id_prefix = id_prefix
        self.event = _new_event()
        self._lock = None
        self._ledger: Ledger | None = None
        self._pending: list[Reservation] = []
        self._changes: dict[Path, _Change] = {}
        self._declared_numbers: dict[str, int] | None = None
        self._declared_ids: set[str] | None = None
        self.warnings: list[str] = []
        self._token: contextvars.Token | None = None

    # -- context management ---------------------------------------------

    def __enter__(self) -> "CanonWrite":
        self._lock = canon_write_lock(self.repository_root, self.timeout, self.canon_name)
        self._lock.__enter__()
        try:
            self._ledger = self._load_or_seed_ledger()
        except BaseException:
            self._lock.__exit__(None, None, None)
            raise
        self._token = _ACTIVE_WRITE.set(self)
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        try:
            if exc_type is None:
                self._commit()
        finally:
            if self._token is not None:
                _ACTIVE_WRITE.reset(self._token)
                self._token = None
            assert self._lock is not None
            self._lock.__exit__(None, None, None)
        return False

    # -- ledger ------------------------------------------------------------

    def _load_or_seed_ledger(self) -> Ledger:
        if ledger_path(self.repository_root, self.canon_name).is_file():
            ledger = read_ledger(self.repository_root, self.canon_name)
            if ledger.problems:
                raise LedgerError(
                    "The reservation ledger has problems; run `forge integrity validate` "
                    "before writing."
                )
            return ledger
        if not _is_temporary_root(self.repository_root):
            raise LedgerError(
                f"No reservation ledger at {ledger_path(self.repository_root, self.canon_name)}. IDs can't be "
                "allocated safely without it."
            )
        # A temporary (test or fixture) root: seed a ledger from what is on disk.
        index = build_index(WorkingTreeSnapshot(self.repository_root, self.canon_name))
        ledger = Ledger(
            header=[
                "# Canon ID reservation ledger (auto-seeded for a temporary root).",
                "# Coverage: working tree only.",
            ]
        )
        for canon_id in sorted(index.all_declared_ids()):
            parsed = parse_id(canon_id)
            if parsed is not None:
                ledger.reservations.append(
                    Reservation(parsed.namespace, parsed.number, canon_id, AUTO_SEED_EVENT)
                )
        ledger.reservations = sorted(set(ledger.reservations))
        write_ledger_atomically(self.repository_root, ledger, self.canon_name)
        return ledger

    # -- allocation ------------------------------------------------------

    def _declared(self) -> tuple[dict[str, int], set[str]]:
        if self._declared_numbers is None or self._declared_ids is None:
            index = build_index(WorkingTreeSnapshot(self.repository_root, self.canon_name))
            numbers: dict[str, int] = {}
            ids = index.all_declared_ids()
            for canon_id in ids:
                parsed = parse_id(canon_id)
                if parsed is not None:
                    numbers[parsed.namespace] = max(numbers.get(parsed.namespace, 0), parsed.number)
            self._declared_numbers, self._declared_ids = numbers, ids
        return self._declared_numbers, self._declared_ids

    def allocate(self, namespace: str) -> str:
        """The next unused ID in ``namespace``, reserved when the write commits."""

        assert self._ledger is not None, "use CanonWrite as a context manager"
        numbers, _ = self._declared()
        highest = max(
            self._ledger.high_water_mark(namespace),
            numbers.get(namespace, 0),
            max((r.number for r in self._pending if r.namespace == namespace), default=0),
        )
        canon_id = format_id(namespace, highest + 1)
        self._pending.append(Reservation(namespace, highest + 1, canon_id, self.event))
        return canon_id

    def allocate_for_type(self, entity_type: str) -> str:
        return self.allocate(namespace_for_type(entity_type, self.id_prefix))

    def reserve_explicit(self, canon_id: str, entity_type: str) -> str:
        """Accept a caller-chosen ID (gap G1) only if it's free and in the right namespace."""

        assert self._ledger is not None, "use CanonWrite as a context manager"
        parsed = parse_id(canon_id)
        expected_namespace = namespace_for_type(entity_type, self.id_prefix)
        if parsed is None:
            raise CanonWriteRejected(f"{canon_id!r} is not a Canon ID of the form {expected_namespace}-000000.")
        if parsed.namespace != expected_namespace:
            raise CanonWriteRejected(
                f"{canon_id} is in {parsed.namespace}, but {entity_type} IDs use {expected_namespace}."
            )
        _, declared = self._declared()
        if canon_id in declared:
            raise CanonWriteRejected(f"{canon_id} is already declared by a Canon record.")
        if self._ledger.is_reserved(canon_id) or any(r.canon_id == canon_id for r in self._pending):
            raise CanonWriteRejected(f"{canon_id} is already reserved and can't be reused.")
        self._pending.append(Reservation(parsed.namespace, parsed.number, canon_id, self.event))
        return canon_id

    # -- staging changes -------------------------------------------------

    def _relative(self, path: Path) -> str:
        resolved = Path(path).resolve()
        try:
            return resolved.relative_to(self.repository_root.resolve()).as_posix()
        except ValueError as error:
            raise CanonWriteRejected(f"{path} is outside the Canon repository.") from error

    def create_file(self, path: Path, content: str | bytes) -> None:
        path = Path(path)
        self._relative(path)
        if path.exists() or path in self._changes:
            raise CanonWriteRejected(f"{path} already exists; refusing to overwrite it.")
        data = content.encode("utf-8") if isinstance(content, str) else content
        self._changes[path] = _Change("create", path, data)

    def write_text(self, path: Path, content: str, encoding: str = "utf-8") -> None:
        """``Path.write_text``-shaped alias of ``create_file`` for code being moved onto this API."""

        self.create_file(Path(path), content.encode(encoding))

    def update_file(self, path: Path, content: str | bytes, *, expected: bytes | None = None) -> None:
        path = Path(path)
        self._relative(path)
        if not path.is_file():
            raise CanonWriteRejected(f"{path} does not exist; nothing to update.")
        data = content.encode("utf-8") if isinstance(content, str) else content
        current = path.read_bytes()
        if expected is not None and current != expected:
            raise CanonWriteRejected(f"{path} changed since it was read; reload and try again.")
        self._changes[path] = _Change("update", path, data, current)

    def remove_tree(self, path: Path) -> None:
        path = Path(path)
        self._relative(path)
        if not path.exists():
            raise CanonWriteRejected(f"{path} does not exist; nothing to remove.")
        self._changes[path] = _Change("remove-tree", path)

    # -- commit ----------------------------------------------------------

    def _proposed_snapshot(self, current: WorkingTreeSnapshot) -> DictSnapshot:
        files = dict(current.files)
        for change in self._changes.values():
            relative = self._relative(change.path)
            if change.kind == "remove-tree":
                prefix = relative.rstrip("/") + "/"
                for key in [k for k in files if k == relative or k.startswith(prefix)]:
                    del files[key]
            else:
                assert change.content is not None
                files[relative] = change.content
        assert self._ledger is not None
        if self._pending:
            proposed_ledger = Ledger(
                header=list(self._ledger.header),
                reservations=list(self._ledger.reservations) + list(self._pending),
            )
            files[ledger_relative_path(self.canon_name)] = proposed_ledger.render().encode()
        return DictSnapshot(files, canon_name=self.canon_name)

    def _check(self) -> None:
        current = WorkingTreeSnapshot(self.repository_root, self.canon_name)
        before = validate(current)
        after = validate(self._proposed_snapshot(current))
        existing = {(f.code, f.canon_id, f.paths) for f in before.findings}
        changed = {self._relative(c.path) for c in self._changes.values()}
        changed_prefixes = tuple(
            self._relative(c.path).rstrip("/") + "/" for c in self._changes.values() if c.kind == "remove-tree"
        )

        def touches(finding: Finding) -> bool:
            return any(
                p in changed or p.startswith(changed_prefixes) or p == ledger_relative_path(self.canon_name)
                for p in finding.paths
            ) or any(r.canon_id in finding.canon_id.split(",") for r in self._pending if r.canon_id)

        new_problems = [
            f
            for f in after.findings
            if f.severity != INFO
            and f.code != BASELINE_STALE
            and (f.code, f.canon_id, f.paths) not in existing
            and touches(f)
        ]

        # Baselined findings fail closed. A baseline entry exempts one exact
        # finding, fingerprint included. If this write changes the records
        # behind any baseline entry -- editing them, or resolving the
        # finding -- the entry can no longer match exactly, so the write is
        # refused and the owner updates the baseline deliberately. This
        # also covers entries that were already stale before the write.
        before_by_key = {(f.code, f.canon_id, f.paths): f for f in before.findings}
        after_by_key = {(f.code, f.canon_id, f.paths): f for f in after.findings}
        for entry in _baseline_entries(current, self.canon_name):
            key = (entry.code, entry.canon_id, entry.paths)
            was, now = before_by_key.get(key), after_by_key.get(key)
            if (was.fingerprint if was else None) == (now.fingerprint if now else None):
                continue
            if now is not None and now.severity != INFO and now not in new_problems:
                new_problems.append(now)
            new_problems.append(
                Finding(
                    BASELINE_STALE,
                    BLOCKING,
                    entry.canon_id,
                    entry.paths,
                    (
                        f"This write changes the records behind baseline entry {entry.code} "
                        f"{entry.canon_id} ({', '.join(entry.paths)}), so the entry would no longer "
                        "match exactly. Review the finding and update the baseline deliberately first."
                    ),
                    entry.fingerprint,
                )
            )
        if new_problems:
            details = "; ".join(f"{f.code} {f.canon_id}: {f.message}" for f in new_problems)
            raise CanonWriteRejected(f"Canon write rejected: {details}", new_problems)

    def _commit(self) -> None:
        if not self._changes and not self._pending:
            return
        self._check()
        if self._pending:
            append_reservations(self.repository_root, list(self._pending), self.canon_name)
        self._apply_changes()

    def _apply_changes(self) -> None:
        created_files: list[Path] = []
        created_dirs: list[Path] = []
        updated: list[tuple[Path, bytes]] = []
        moved_trees: list[tuple[Path, Path]] = []
        temp_files: list[str] = []
        trash = Path(
            tempfile.mkdtemp(prefix=".trash-", dir=integrity_directory(self.repository_root, self.canon_name))
        )
        try:
            for change in sorted(self._changes.values(), key=lambda c: str(c.path)):
                if change.kind == "remove-tree":
                    destination = trash / str(len(moved_trees))
                    os.replace(change.path, destination)
                    moved_trees.append((change.path, destination))
                    continue
                parent = change.path.parent
                missing: list[Path] = []
                while not parent.exists():
                    missing.append(parent)
                    parent = parent.parent
                for directory in reversed(missing):
                    directory.mkdir()
                    created_dirs.append(directory)
                assert change.content is not None
                fd, temp_name = tempfile.mkstemp(prefix=".canon-", suffix=".tmp", dir=change.path.parent)
                temp_files.append(temp_name)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(change.content)
                    handle.flush()
                    os.fsync(handle.fileno())
                mode = (change.path.stat().st_mode & 0o777) if change.path.exists() else 0o644
                os.chmod(temp_name, mode)
                if change.kind == "create":
                    if change.path.exists():
                        os.unlink(temp_name)
                        raise CanonWriteRejected(f"{change.path} appeared during the write.")
                    os.replace(temp_name, change.path)
                    created_files.append(change.path)
                else:
                    assert change.expected is not None
                    os.replace(temp_name, change.path)
                    updated.append((change.path, change.expected))
        except BaseException:
            for path in reversed(created_files):
                try:
                    path.unlink()
                except OSError:
                    pass
            for path, original in reversed(updated):
                try:
                    path.write_bytes(original)
                except OSError:
                    pass
            for original_path, moved in reversed(moved_trees):
                try:
                    os.replace(moved, original_path)
                except OSError:
                    pass
            for temp_name in temp_files:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
            for directory in reversed(created_dirs):
                try:
                    directory.rmdir()
                except OSError:
                    pass
            shutil.rmtree(trash, ignore_errors=True)
            raise
        shutil.rmtree(trash, ignore_errors=True)


@contextlib.contextmanager
def open_canon_write(knowledge_root: Path, **options) -> Iterator["CanonWrite"]:
    """Join the ``CanonWrite`` already open for this root, or open one.

    Writers call this so an operation that calls another writer (for
    example a pipeline that records a ProductionAsset) stays one
    transaction instead of deadlocking on the lock.
    """

    current = _ACTIVE_WRITE.get()
    if current is not None and current.knowledge_root.resolve() == Path(knowledge_root).resolve():
        yield current
        return
    with CanonWrite(knowledge_root, **options) as write:
        yield write


def reserve_explicit_or_allocate(write: CanonWrite, entity_type: str, explicit_id: str | None) -> str:
    """Use a caller-supplied ID if it's free (G1); otherwise allocate the next one."""

    if explicit_id:
        return write.reserve_explicit(explicit_id, entity_type)
    return write.allocate_for_type(entity_type)


__all__ = [
    "CanonWrite",
    "CanonWriteRequired",
    "active_write",
    "open_canon_write",
    "reserve_ids",
    "CanonWriteRejected",
    "LedgerError",
    "reserve_explicit_or_allocate",
]


def reserve_ids(knowledge_root: Path, namespace: str, count: int = 1, **options) -> list[str]:
    """Reserve IDs now, before their files exist.

    For long-running writers (artwork and voice generation) that need an
    ID for their media folder before the record is written. The IDs are
    committed to the ledger at once and are never handed out again,
    even if the record is never written.
    """

    with open_canon_write(knowledge_root, **options) as write:
        return [write.allocate(namespace) for _ in range(count)]


def knowledge_root_of(record_path: Path) -> Path:
    """The Canon root a record file belongs to.

    The nearest ancestor named ``knowledge``; otherwise the folder two
    levels above the record folder (``<root>/<collection>/<record>/entity.yaml``).
    """

    path = Path(record_path).resolve()
    for parent in path.parents:
        if parent.name == "knowledge":
            return parent
    return path.parents[2]


def update_record_file(
    record_path: Path,
    content: str | bytes,
    *,
    canon_id: str | None = None,
    knowledge_root: Path | None = None,
) -> None:
    """Rewrite one existing Canon record through the shared write path (G3, G4).

    Refuses if ``canon_id`` is declared by more than one file, so an edit
    can never silently pick one of two duplicates. Joins the open
    ``CanonWrite`` for this root if there is one (the change is then
    written when that write commits); otherwise runs as its own
    locked, validated write.
    """

    from numeria_forge.integrity.resolver import assert_unambiguous

    root = Path(knowledge_root) if knowledge_root is not None else knowledge_root_of(record_path)
    with open_canon_write(root) as write:
        if canon_id:
            assert_unambiguous(root, canon_id, Path(record_path))
        write.update_file(Path(record_path), content)
