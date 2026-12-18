"""Cross-process lock for Canon writes (canon-write-integrity §5.2).

Every supported writer (Studio backend, ``forge`` CLI, production
worker) takes the exclusive lock for the whole allocate-validate-write
operation. Readers that need a consistent graph take the shared lock, so
they never observe a half-finished multi-file operation.

The lock is an advisory ``flock`` on ``canon-integrity/.write.lock``.
It is not reliable on network or cloud-synced folders (iCloud Drive):
implementation and verification run in a local working copy.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import os
import time
from collections.abc import Iterator
from pathlib import Path

from numeria_forge.integrity.ledger import DEFAULT_CANON_NAME, integrity_directory

LOCK_FILENAME = ".write.lock"
DEFAULT_TIMEOUT_SECONDS = 30.0


class CanonLockTimeout(TimeoutError):
    """Another writer held the Canon lock for longer than the timeout."""


def lock_path(repository_root: Path, canon_name: str = DEFAULT_CANON_NAME) -> Path:
    return integrity_directory(repository_root, canon_name) / LOCK_FILENAME


@contextlib.contextmanager
def _flock(path: Path, mode: int, timeout: float) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
                break
            except OSError as error:
                if error.errno not in (errno.EAGAIN, errno.EACCES):
                    raise
                if time.monotonic() >= deadline:
                    raise CanonLockTimeout(
                        f"Timed out after {timeout:.0f}s waiting for the Canon lock ({path})."
                    ) from error
                time.sleep(0.05)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


@contextlib.contextmanager
def canon_write_lock(
    repository_root: Path,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    canon_name: str = DEFAULT_CANON_NAME,
) -> Iterator[None]:
    """Exclusive lock held for one whole Canon write operation."""

    with _flock(lock_path(repository_root, canon_name), fcntl.LOCK_EX, timeout):
        yield


@contextlib.contextmanager
def canon_read_lock(
    repository_root: Path,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    canon_name: str = DEFAULT_CANON_NAME,
) -> Iterator[None]:
    """Shared lock for readers, if this root is managed by a ledger.

    A root without a ``canon-integrity/`` folder has no writers using the
    lock, so there is nothing to wait for and no lock file is created.
    """

    if not integrity_directory(repository_root, canon_name).is_dir():
        yield
        return
    # A reader inside this context's own open write already holds the
    # exclusive lock (and must see its own staged view); don't deadlock.
    from numeria_forge.integrity.writer import _ACTIVE_WRITE

    current = _ACTIVE_WRITE.get()
    if current is not None and current.knowledge_root.resolve() == (repository_root / canon_name).resolve():
        yield
        return
    with _flock(lock_path(repository_root, canon_name), fcntl.LOCK_SH, timeout):
        yield
