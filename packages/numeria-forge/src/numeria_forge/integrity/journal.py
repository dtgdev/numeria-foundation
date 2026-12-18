"""Write-ahead journal and crash recovery for Canon writes (D9, Studio Draft Lane §4.7).

Every ``CanonWrite`` that changes files runs these steps, each durable
before the next begins:

1. **Prepare:** the new content of every created, updated or companion
   file, a pre-image of every updated file, and any rollback content
   for the companion file are written under
   ``<integrity>/.journal/<transaction>/`` and flushed.
2. **Journal:** ``<integrity>/.journal/<transaction>.json`` is written
   with status ``pending`` (temp file, flush, rename, flush the folder).
   It lists every intended change.
3. **Ledger:** the reservations are appended (durably).
4. **Apply:** each prepared file is renamed into place and removed
   folders are moved into the transaction's ``trash/``; the affected
   folders are flushed.
5. **Mark complete:** the journal is rewritten with status ``complete``
   and flushed, file and folder. Only now is the transaction committed.
6. **Clean up:** the transaction folder is deleted, then the journal
   file, and the folder is flushed.

**Recovery** (at backend start, and at the start of every ``CanonWrite``
while holding the write lock) handles every journal it finds:

* ``pending``: roll back. Created files and folders are removed,
  updated files are restored from their pre-images, removed folders are
  moved back, and the companion file is restored, or set to its
  rollback content when the caller gave one. Ledger reservations stay
  (burned IDs).
* ``complete``: finish the cleanup. Nothing is rolled back.

Every recovery step checks the current state first, so recovery can be
interrupted and run again. If a pending journal needs a pre-image (or
rollback content) that is missing or doesn't match its recorded hash,
recovery stops with ``IncompleteWriteError`` and writes stay refused until
the owner repairs it: it never guesses.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import signal
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from numeria_forge.integrity.durable import full_fsync, fsync_dir, write_bytes_durably, write_new_file
from numeria_forge.integrity.ledger import DEFAULT_CANON_NAME, LedgerError, integrity_directory

JOURNAL_DIRECTORY_NAME = ".journal"
JOURNAL_VERSION = 1
PENDING = "pending"
COMPLETE = "complete"

#: Test-only crash injection. Honoured only for a Canon root under the OS
#: temp folder, so it can never fire on a real Canon.
CRASH_ENV = "NUMERIA_INTEGRITY_TEST_CRASH_AT"


class IncompleteWriteError(LedgerError):
    """A Canon write was interrupted and can't be recovered automatically."""


class CommitOutcomeUnknown(IncompleteWriteError):
    """The complete marker is in place but couldn't be confirmed durable.

    Nothing is rolled back and nothing is cleaned up: the journal and every
    pre-image stay on disk, and recovery decides the outcome (committed if
    the marker survives, a full rollback if a power loss undid it). Writes
    proceed again once recovery has run."""


def journal_directory(repository_root: Path, canon_name: str = DEFAULT_CANON_NAME) -> Path:
    return integrity_directory(repository_root, canon_name) / JOURNAL_DIRECTORY_NAME


def journal_files(repository_root: Path, canon_name: str = DEFAULT_CANON_NAME) -> list[Path]:
    directory = journal_directory(repository_root, canon_name)
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir() if p.is_file() and p.suffix == ".json" and not p.name.startswith("."))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha(path: Path) -> str | None:
    try:
        return sha256(path.read_bytes())
    except FileNotFoundError:
        return None
    except IsADirectoryError:
        return "<directory>"


def _is_temporary(path: Path) -> bool:
    try:
        resolved = path.resolve()
        temp = Path(tempfile.gettempdir()).resolve()
    except OSError:
        return False
    return temp in resolved.parents


def crash_point(repository_root: Path, name: str) -> None:
    """Test hook: SIGKILL this process at ``name`` (temporary roots only)."""

    target = os.environ.get(CRASH_ENV)
    if target and target == name and _is_temporary(repository_root):
        os.kill(os.getpid(), signal.SIGKILL)


def new_transaction_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"txn-{stamp}-{secrets.token_hex(6)}"


class Journal:
    """One transaction's journal: the record file plus its folder of prepared data."""

    def __init__(self, repository_root: Path, canon_name: str, transaction: str, data: dict) -> None:
        self.repository_root = repository_root
        self.canon_name = canon_name
        self.transaction = transaction
        self.data = data
        self.directory = journal_directory(repository_root, canon_name)
        self.folder = self.directory / transaction
        self.path = self.directory / f"{transaction}.json"
        self.complete_in_place = False

    # -- writing ---------------------------------------------------------

    def _write_record(self) -> None:
        payload = json.dumps(self.data, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        write_bytes_durably(self.path, payload, prefix=".journal-")

    def write_pending(self) -> None:
        self.data["status"] = PENDING
        self._write_record()

    def mark_complete(self) -> None:
        """Step 5. Once the complete record has been renamed into place the
        transaction may be committed, so ``complete_in_place`` is set at that
        moment, *before* the folder flush. If that flush then fails, the caller
        must not roll back: either the rename survives (recovery finishes the
        transaction) or a power loss undoes it (the journal is still pending,
        every pre-image is still there, and recovery rolls back in full)."""

        self.data["status"] = COMPLETE
        payload = json.dumps(self.data, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        fd, temp_name = tempfile.mkstemp(prefix=".journal-", suffix=".tmp", dir=self.directory)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                full_fsync(handle.fileno())
            os.chmod(temp_name, 0o644)
            os.replace(temp_name, self.path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
        self.complete_in_place = True
        crash_point(self.repository_root, "complete-renamed")
        fsync_dir(self.directory)

    def cleanup(self) -> None:
        crash_point(self.repository_root, "cleanup-started")
        pre = self.folder / "pre"
        if pre.exists():
            shutil.rmtree(pre)
        crash_point(self.repository_root, "cleanup-mid")
        if self.folder.exists():
            shutil.rmtree(self.folder)
        fsync_dir(self.directory)
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        fsync_dir(self.directory)
        crash_point(self.repository_root, "journal-removed")

    # -- recovery --------------------------------------------------------

    def _prepared_bytes(self, relative: str, expected_sha: str, what: str, target: Path) -> bytes:
        source = self.folder / relative
        try:
            data = source.read_bytes()
        except OSError as error:
            raise IncompleteWriteError(
                f"Interrupted Canon write {self.transaction}: the {what} for {target} is missing ({error}). "
                "Writes stay refused until this is repaired by hand."
            ) from error
        if sha256(data) != expected_sha:
            raise IncompleteWriteError(
                f"Interrupted Canon write {self.transaction}: the {what} for {target} is damaged "
                "(hash mismatch). Writes stay refused until this is repaired by hand."
            )
        return data

    def _verify_rollback_inputs(self) -> None:
        for change in self.data.get("changes", []):
            if change["kind"] == "remove-tree":
                continue
            path = Path(change["path"])
            current = _file_sha(path)
            if change["kind"] == "companion" and change.get("rollback"):
                relative, sha, what = change["rollback"], change["rollback_sha256"], "rollback content"
            elif change.get("existed"):
                relative, sha, what = change["pre_image"], change["pre_sha256"], "pre-image"
            else:
                continue
            if current != sha:
                self._prepared_bytes(relative, sha, what, path)

    def roll_back(self) -> list[str]:
        """Undo a pending transaction. Idempotent; raises ``IncompleteWriteError`` if it can't."""

        # Check first: every pre-image or rollback content this rollback
        # will need must be present and intact before anything is changed,
        # so a damaged journal leaves the files exactly as recovery found them.
        self._verify_rollback_inputs()
        actions: list[str] = []
        touched: set[Path] = set()
        for change in reversed(self.data.get("changes", [])):
            kind = change["kind"]
            path = Path(change["path"])
            touched.add(path.parent)
            current = _file_sha(path)
            if kind == "remove-tree":
                trash = self.folder / change["trash"]
                if trash.exists():
                    if path.exists():
                        raise IncompleteWriteError(
                            f"Interrupted Canon write {self.transaction}: {path} exists and its removed copy is "
                            "still in the journal's trash. Writes stay refused until this is repaired by hand."
                        )
                    path.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(trash, path)
                    actions.append(f"moved back {path}")
                    crash_point(self.repository_root, "recovery-step")
                elif not path.exists():
                    raise IncompleteWriteError(
                        f"Interrupted Canon write {self.transaction}: removed folder {path} is gone from both "
                        "its place and the journal's trash."
                    )
                continue

            # The state the file must end in.
            if kind == "companion" and change.get("rollback"):
                desired_sha = change["rollback_sha256"]
                desired = ("rollback", change["rollback"], desired_sha, "rollback content")
            elif change.get("existed"):
                desired_sha = change["pre_sha256"]
                desired = ("pre", change["pre_image"], desired_sha, "pre-image")
            else:
                desired_sha = None
                desired = None

            if desired is None:
                # Created by this transaction: remove it if it's ours.
                if current is None:
                    continue
                if current != change["new_sha256"]:
                    raise IncompleteWriteError(
                        f"Interrupted Canon write {self.transaction}: {path} was created by this write but "
                        "now has different content. Writes stay refused until this is repaired by hand."
                    )
                path.unlink()
                actions.append(f"removed {path}")
                crash_point(self.repository_root, "recovery-step")
                continue

            if current == desired_sha:
                continue
            if current is not None and current not in (change.get("new_sha256"), change.get("pre_sha256")):
                raise IncompleteWriteError(
                    f"Interrupted Canon write {self.transaction}: {path} has content this write didn't "
                    "produce. Writes stay refused until this is repaired by hand."
                )
            _, relative, sha, what = desired
            data = self._prepared_bytes(relative, sha, what, path)
            path.parent.mkdir(parents=True, exist_ok=True)
            write_bytes_durably(path, data, mode=change.get("mode", 0o644), prefix=".canon-restore-")
            actions.append(f"restored {path}")
            crash_point(self.repository_root, "recovery-step")

        for change in reversed(self.data.get("changes", [])):
            for directory in reversed([Path(d) for d in change.get("created_dirs", [])]):
                try:
                    directory.rmdir()
                    touched.add(directory.parent)
                    actions.append(f"removed folder {directory}")
                except OSError:
                    pass
        for directory in sorted(touched):
            if directory.is_dir():
                fsync_dir(directory)
        return actions

    def remove(self) -> None:
        """Delete the journal after a rollback or a finished commit."""

        if self.folder.exists():
            shutil.rmtree(self.folder)
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        fsync_dir(self.directory)

    @classmethod
    def load(cls, path: Path, repository_root: Path, canon_name: str) -> "Journal":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise IncompleteWriteError(
                f"Interrupted Canon write journal {path.name} can't be read ({error}). "
                "Writes stay refused until this is repaired by hand."
            ) from error
        if not isinstance(data, dict) or data.get("version") != JOURNAL_VERSION or data.get("status") not in (
            PENDING,
            COMPLETE,
        ):
            raise IncompleteWriteError(
                f"Interrupted Canon write journal {path.name} isn't a journal this version understands. "
                "Writes stay refused until this is repaired by hand."
            )
        return cls(repository_root, canon_name, path.stem, data)


def recover(repository_root: Path, canon_name: str = DEFAULT_CANON_NAME) -> list[str]:
    """Recover every interrupted write. The caller must hold the Canon write lock."""

    directory = journal_directory(repository_root, canon_name)
    if not directory.is_dir():
        return []
    actions: list[str] = []
    for path in journal_files(repository_root, canon_name):
        journal = Journal.load(path, repository_root, canon_name)
        if journal.data["status"] == PENDING:
            actions.extend(journal.roll_back())
            actions.append(f"rolled back {journal.transaction}")
        else:
            actions.append(f"finished {journal.transaction}")
        journal.remove()
    # Folders without a journal file were still being prepared: nothing
    # was applied, so they are discarded. Leftover temp files too.
    known = {p.stem for p in journal_files(repository_root, canon_name)}
    for entry in directory.iterdir():
        if entry.is_dir() and entry.name not in known:
            shutil.rmtree(entry, ignore_errors=True)
            actions.append(f"discarded unprepared {entry.name}")
        elif entry.is_file() and entry.name.startswith(".") and entry.name.endswith(".tmp"):
            entry.unlink(missing_ok=True)
    if actions:
        fsync_dir(directory)
    return actions


def recover_incomplete_writes(knowledge_root: Path, *, timeout: float | None = None) -> list[str]:
    """Take the Canon write lock and recover. For backend start-up and ``forge integrity recover``."""

    from numeria_forge.integrity.lock import DEFAULT_TIMEOUT_SECONDS, canon_write_lock

    knowledge_root = Path(knowledge_root)
    repository_root = knowledge_root.parent
    canon_name = knowledge_root.name
    if not integrity_directory(repository_root, canon_name).is_dir():
        return []
    with canon_write_lock(repository_root, timeout or DEFAULT_TIMEOUT_SECONDS, canon_name):
        return recover(repository_root, canon_name)


__all__ = [
    "CRASH_ENV",
    "CommitOutcomeUnknown",
    "IncompleteWriteError",
    "Journal",
    "crash_point",
    "journal_directory",
    "journal_files",
    "new_transaction_id",
    "recover",
    "recover_incomplete_writes",
    "sha256",
    "write_new_file",
]
