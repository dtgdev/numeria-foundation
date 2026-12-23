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
import hashlib
import os
import re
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
from numeria_forge.integrity.durable import fsync_dir, write_new_file
from numeria_forge.integrity.journal import (
    CommitOutcomeUnknown,
    IncompleteWriteError,
    Journal,
    crash_point,
    journal_directory,
    new_transaction_id,
    recover,
)
from numeria_forge.integrity.lock import DEFAULT_TIMEOUT_SECONDS, canon_write_lock
from numeria_forge.integrity.snapshot import DictSnapshot, WorkingTreeSnapshot, is_scanned_path
from numeria_forge.integrity.validator import (
    BASELINE_STALE,
    BLOCKING,
    INFO,
    Finding,
    ledger_relative_path,
    validate,
)
from numeria_forge.integrity.request_gate import require_authorized_request
from numeria_forge.canon_access import (
    CanonAccessNotConfigured,
    require_canon_access_ready,
    require_fresh_bootstrap_allowed,
)

AUTO_SEED_EVENT = "auto-seed-temporary-root"

#: A6: the media files ``CanonWrite.write_media`` accepts. Generated and
#: uploaded artwork images and voice audio. Anything else (YAML records in
#: particular) must go through ``create_file``/``update_file`` so it is
#: validated as Canon.
MEDIA_SUFFIXES = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".wav", ".mp3", ".ogg", ".m4a", ".flac", ".aac"}
)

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


#: A caller-supplied ledger event label (D8, Studio Draft Lane): letters,
#: digits, ``.``, ``_`` and ``-``; 1-128 characters, starting with a letter
#: or digit. No whitespace, so it can never break the tab-separated ledger
#: line.
EVENT_LABEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


class EventLabelAlreadyUsed(CanonWriteRejected):
    """A transaction labelled ``event`` already reserved IDs (D8 guard).

    Raised before this transaction reserves anything, so nothing was
    reserved or written. ``reserved_ids`` lists the IDs that the earlier
    transaction with this label reserved.
    """

    def __init__(self, event: str, reserved_ids: list[str]) -> None:
        super().__init__(
            f"Ledger event {event} has already reserved IDs ({', '.join(reserved_ids)}); "
            "a transaction with this label must not run again."
        )
        self.event = event
        self.reserved_ids = reserved_ids


def validate_event_label(event: str) -> str:
    if not isinstance(event, str) or not EVENT_LABEL_PATTERN.fullmatch(event):
        raise ValueError(
            f"{event!r} is not a valid ledger event label: use 1-128 letters, digits, '.', '_' or '-', "
            "starting with a letter or digit."
        )
    return event


def _new_event() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"alloc-{stamp}-{secrets.token_hex(4)}"


@dataclass
class _Change:
    kind: str  # "create" | "update" | "remove-tree" | "companion"
    path: Path
    content: bytes | None = None
    expected: bytes | None = None
    on_rollback: bytes | None = None  # companion only


class CanonWrite:
    def __init__(
        self,
        knowledge_root: Path,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        id_prefix: str = DEFAULT_ID_PREFIX,
        event: str | None = None,
        setup_bootstrap_workspace_id: str | None = None,
        setup_fresh_bootstrap: bool = False,
    ) -> None:
        """``event``: a caller-supplied ledger event label (D8). Every
        reservation row this transaction appends carries it. If the
        ledger already has any row with this label, the transaction is
        refused on entry with ``EventLabelAlreadyUsed``, before anything is
        reserved, so a label works as an idempotency key: a transaction
        with it runs at most once. Without ``event`` a unique label is
        generated, as before."""
        self.knowledge_root = Path(knowledge_root)
        self.repository_root = self.knowledge_root.parent
        self.canon_name = self.knowledge_root.name
        self.timeout = timeout
        self.id_prefix = id_prefix
        self.event_supplied = event is not None
        self.event = validate_event_label(event) if event is not None else _new_event()
        self.setup_bootstrap_workspace_id = setup_bootstrap_workspace_id
        # A12: `forge canon access bootstrap` only. Re-checked under the
        # lock below: allowed only while the Canon has no memberships.
        self.setup_fresh_bootstrap = setup_fresh_bootstrap
        self._lock = None
        self._ledger: Ledger | None = None
        self._pending: list[Reservation] = []
        self._changes: dict[Path, _Change] = {}
        self._declared_numbers: dict[str, int] | None = None
        self._declared_ids: set[str] | None = None
        self.warnings: list[str] = []
        self.recovered: list[str] = []
        self.transaction: str | None = None
        self._token: contextvars.Token | None = None

    # -- context management ---------------------------------------------

    def __enter__(self) -> "CanonWrite":
        # A2: inside an HTTP request, only a request the backend's Canon
        # write guard authorized may write. Checked before the lock, so an
        # unguarded route can't even touch the lock file.
        require_authorized_request()
        self._lock = canon_write_lock(self.repository_root, self.timeout, self.canon_name)
        self._lock.__enter__()
        try:
            # Access setup is checked under the same cross-process lock as
            # the write, so membership/configuration cannot change between
            # authorization and commit. Raw temporary Canon roots without a
            # Foundation manifest remain usable for isolated low-level tests.
            if self.setup_fresh_bootstrap:
                if not (self.repository_root / "numeria.yaml").is_file():
                    raise CanonAccessNotConfigured(
                        "numeria.yaml is required before Canon writes are enabled"
                    )
                # Finish or roll back an interrupted earlier bootstrap first,
                # so the "no memberships" check sees a consistent Canon.
                self.recovered = recover(self.repository_root, self.canon_name)
                require_fresh_bootstrap_allowed(self.knowledge_root)
            elif (self.repository_root / "numeria.yaml").is_file():
                require_canon_access_ready(
                    self.knowledge_root,
                    bootstrap_workspace_id=self.setup_bootstrap_workspace_id,
                )
            elif not _is_temporary_root(self.repository_root):
                raise CanonAccessNotConfigured(
                    "numeria.yaml is required before Canon writes are enabled"
                )
            # D9: finish or roll back any interrupted write before reading
            # anything, while holding the write lock.
            self.recovered = [*self.recovered, *recover(self.repository_root, self.canon_name)]
            self._ledger = self._load_or_seed_ledger()
            if self.event_supplied:
                # D8 guard: checked once, before this transaction reserves
                # any ID. Rows this transaction appends later all carry the
                # label and are never checked against it.
                earlier = self._ledger.reservations_for_event(self.event)
                if earlier:
                    raise EventLabelAlreadyUsed(self.event, sorted(r.canon_id for r in earlier))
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

    def write_companion(
        self, path: Path, content: str | bytes, *, on_rollback: str | bytes | None = None
    ) -> None:
        """Write one file outside the Canon as part of this transaction (D8).

        For a record that must become durable exactly when the Canon change
        does, such as a Studio draft's promotion record. It's written,
        rolled back and (with the journal) recovered together with the
        Canon files, but it isn't validated as Canon. It must be outside
        the Canon root and the integrity folder. One per transaction;
        an existing file is replaced.

        ``on_rollback``: what the file should contain if the transaction is
        rolled back (in-process or by crash recovery), for example a
        promotion record marked failed. Without it, a rollback restores the
        file's previous state.
        """

        path = Path(path)
        if not path.is_absolute():
            raise CanonWriteRejected(f"The companion file path must be absolute: {path}")
        resolved = path.resolve()
        for forbidden in (
            self.knowledge_root.resolve(),
            integrity_directory(self.repository_root, self.canon_name).resolve(),
        ):
            if resolved == forbidden or forbidden in resolved.parents:
                raise CanonWriteRejected(f"The companion file {path} must be outside {forbidden}.")
        existing = [c for c in self._changes.values() if c.kind == "companion"]
        if existing and existing[0].path != path:
            raise CanonWriteRejected("A Canon write can include only one companion file.")
        if path.is_dir():
            raise CanonWriteRejected(f"The companion file {path} is a folder.")
        data = content.encode("utf-8") if isinstance(content, str) else content
        current = path.read_bytes() if path.is_file() else None
        if existing:
            current = existing[0].expected
        rollback = on_rollback.encode("utf-8") if isinstance(on_rollback, str) else on_rollback
        self._changes[path] = _Change("companion", path, data, current, rollback)

    def write_media(self, path: Path, data: bytes) -> None:
        """Stage a generated or uploaded media file in this write (A6).

        The file is journaled with the records it belongs to: a rolled-back
        or interrupted-before-commit write leaves no media file behind (and
        removes any folder the write created), a committed write keeps it,
        and crash recovery treats it like any other file. It isn't
        validated as Canon. An existing file at ``path`` is replaced, and
        restored if the write rolls back.

        Only files with a media suffix (``MEDIA_SUFFIXES``) inside the Canon
        root are accepted; symlinks and folders are refused.
        """

        path = Path(path)
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("write_media() takes the file's bytes.")
        if path.suffix.lower() not in MEDIA_SUFFIXES:
            raise CanonWriteRejected(
                f"{path.name} is not a media file ({', '.join(sorted(MEDIA_SUFFIXES))}); "
                "records go through create_file/update_file."
            )
        if path.is_symlink():
            raise CanonWriteRejected(f"{path} is a symlink; refusing to write media through it.")
        self._relative(path)
        root = self.knowledge_root.resolve()
        resolved = Path(os.path.abspath(path)).parent.resolve() / path.name
        if root not in resolved.parents:
            raise CanonWriteRejected(f"{path} is outside the Canon root {self.knowledge_root}.")
        if path in self._changes:
            raise CanonWriteRejected(f"{path} is already part of this write.")
        if path.exists():
            if not path.is_file():
                raise CanonWriteRejected(f"{path} exists and is not a regular file.")
            self._changes[path] = _Change("update", path, bytes(data), path.read_bytes())
        else:
            self._changes[path] = _Change("create", path, bytes(data))

    def staged_files(self) -> list[tuple[Path, str, str | None]]:
        """The changes staged so far: ``(path, kind, sha256 of new content)``.

        Read-only. Lets a caller record, inside the same transaction, what
        each changed file will contain (Studio Draft Lane promotion records).
        """

        return [
            (
                change.path,
                change.kind,
                hashlib.sha256(change.content).hexdigest() if change.content is not None else None,
            )
            for change in sorted(self._changes.values(), key=lambda c: str(c.path))
        ]

    def pending_ids(self) -> list[str]:
        """IDs allocated or reserved in this transaction so far."""

        return [r.canon_id for r in self._pending]

    def _canon_changes(self) -> list[_Change]:
        return [c for c in self._changes.values() if c.kind != "companion"]

    def remove_tree(self, path: Path) -> None:
        path = Path(path)
        self._relative(path)
        if not path.exists():
            raise CanonWriteRejected(f"{path} does not exist; nothing to remove.")
        self._changes[path] = _Change("remove-tree", path)

    # -- commit ----------------------------------------------------------

    def _proposed_snapshot(self, current: WorkingTreeSnapshot) -> DictSnapshot:
        files = dict(current.files)
        for change in self._canon_changes():
            relative = self._relative(change.path)
            if change.kind != "remove-tree" and not is_scanned_path(relative, self.canon_name):
                # Media files (A6) and other non-record files aren't part of
                # what the validator reads.
                continue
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
        changed = {self._relative(c.path) for c in self._canon_changes()}
        changed_prefixes = tuple(
            self._relative(c.path).rstrip("/") + "/" for c in self._canon_changes() if c.kind == "remove-tree"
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
        if not self._changes:
            # Reservations only (``reserve_ids``): one durable ledger append.
            append_reservations(self.repository_root, list(self._pending), self.canon_name)
            return
        journal = self._prepare_journal()
        crash_point(self.repository_root, "journal-pending")
        try:
            if self._pending:
                append_reservations(self.repository_root, list(self._pending), self.canon_name)
            crash_point(self.repository_root, "ledger-appended")
            self._apply(journal)
            journal.mark_complete()
            crash_point(self.repository_root, "complete-marked")
        except BaseException as error:
            if journal.complete_in_place:
                # The commit marker was renamed in: never roll back from here
                # (see Journal.mark_complete). Recovery decides the outcome.
                raise CommitOutcomeUnknown(
                    f"Canon write {journal.transaction} reached its commit marker, but the marker couldn't be "
                    f"confirmed durable ({error}). Nothing was rolled back; recovery will finish or roll back "
                    "the whole write."
                ) from error
            try:
                journal.roll_back()
                journal.remove()
            except Exception as rollback_error:  # noqa: BLE001 - recovery reports it on the next write
                self.warnings.append(f"Rollback of {journal.transaction} is incomplete: {rollback_error}")
            raise
        try:
            journal.cleanup()
        except OSError as error:
            # Committed; the next write's recovery finishes the cleanup.
            self.warnings.append(f"Cleanup of {journal.transaction} is incomplete: {error}")

    # -- D9 journal ----------------------------------------------------------

    def _prepare_journal(self) -> Journal:
        """Step 1 (prepare) and step 2 (durable pending journal)."""

        self.transaction = new_transaction_id()
        directory = journal_directory(self.repository_root, self.canon_name)
        directory.mkdir(parents=True, exist_ok=True)
        journal = Journal(
            self.repository_root,
            self.canon_name,
            self.transaction,
            {"version": 1, "transaction": self.transaction, "event": self.event, "changes": []},
        )
        folder = journal.folder
        try:
            for sub in ("new", "pre", "rollback", "trash"):
                (folder / sub).mkdir(parents=True)
            entries = []
            for index, change in enumerate(sorted(self._changes.values(), key=lambda c: str(c.path))):
                path = Path(os.path.abspath(change.path))
                entry: dict = {"index": index, "kind": change.kind, "path": str(path)}
                if change.kind == "remove-tree":
                    entry["trash"] = f"trash/{index}"
                    entries.append(entry)
                    continue
                assert change.content is not None
                missing: list[str] = []
                parent = path.parent
                while not parent.exists():
                    missing.append(str(parent))
                    parent = parent.parent
                entry["created_dirs"] = list(reversed(missing))
                existed = change.kind == "update" or (change.kind == "companion" and change.expected is not None)
                entry["existed"] = existed
                entry["mode"] = (path.stat().st_mode & 0o777) if existed and path.exists() else 0o644
                write_new_file(folder / "new" / str(index), change.content)
                os.chmod(folder / "new" / str(index), entry["mode"])
                entry["new"] = f"new/{index}"
                entry["new_sha256"] = hashlib.sha256(change.content).hexdigest()
                # Read the prepared copy back before anything is committed:
                # the file renamed into place is this exact copy, so a
                # truncated or corrupted write is caught here and rolled back.
                if hashlib.sha256((folder / "new" / str(index)).read_bytes()).hexdigest() != entry["new_sha256"]:
                    raise CanonWriteRejected(
                        f"The prepared copy of {path.name} doesn't match what was written; nothing was changed."
                    )
                if existed:
                    assert change.expected is not None
                    write_new_file(folder / "pre" / str(index), change.expected)
                    entry["pre_image"] = f"pre/{index}"
                    entry["pre_sha256"] = hashlib.sha256(change.expected).hexdigest()
                if change.kind == "companion" and change.on_rollback is not None:
                    write_new_file(folder / "rollback" / str(index), change.on_rollback)
                    entry["rollback"] = f"rollback/{index}"
                    entry["rollback_sha256"] = hashlib.sha256(change.on_rollback).hexdigest()
                entries.append(entry)
            journal.data["changes"] = entries
            for sub in ("new", "pre", "rollback", "trash"):
                fsync_dir(folder / sub)
            fsync_dir(folder)
            crash_point(self.repository_root, "prepared")
            journal.write_pending()
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return journal

    def _apply(self, journal: Journal) -> None:
        """Step 4: rename prepared files into place; move removed folders to trash."""

        touched: set[Path] = set()
        changes = journal.data["changes"]
        for position, entry in enumerate(changes, start=1):
            path = Path(entry["path"])
            if entry["kind"] == "remove-tree":
                os.replace(path, journal.folder / entry["trash"])
                touched.add(path.parent)
            else:
                for directory in entry.get("created_dirs", []):
                    Path(directory).mkdir(exist_ok=True)
                    touched.add(Path(directory).parent)
                if entry["kind"] == "create" and path.exists():
                    raise CanonWriteRejected(f"{path} appeared during the write.")
                os.replace(journal.folder / entry["new"], path)
                touched.add(path.parent)
            crash_point(self.repository_root, f"applied-{position}")
            if position == (len(changes) + 1) // 2:
                crash_point(self.repository_root, "applied-mid")
        crash_point(self.repository_root, "applied-last")
        for directory in sorted(touched):
            fsync_dir(directory)
        fsync_dir(journal.folder / "trash")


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
    "CommitOutcomeUnknown",
    "IncompleteWriteError",
    "EVENT_LABEL_PATTERN",
    "EventLabelAlreadyUsed",
    "validate_event_label",
    "CanonWrite",
    "CanonWriteRequired",
    "active_write",
    "open_canon_write",
    "reserve_ids",
    "CanonWriteRejected",
    "LedgerError",
    "MEDIA_SUFFIXES",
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
