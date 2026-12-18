"""Durable file operations for Canon writes (D9, Studio Draft Lane).

On macOS ``fsync()`` hands data to the drive but doesn't make the drive
flush its own cache; durability against power loss needs
``fcntl(F_FULLFSYNC)``. The owner's check of the deployment folder
(Phase 0 report §5.1, APFS) measured ``fsync`` at 0.09 ms and
``F_FULLFSYNC`` at 6.85 ms, consistent with that. Elsewhere (Linux)
``fsync`` is the full flush.

A rename is durable only once its folder is flushed too, so every
"write then rename" here also flushes the folder.
"""

from __future__ import annotations

import fcntl
import os
import sys
import tempfile
from pathlib import Path

_FULLFSYNC = getattr(fcntl, "F_FULLFSYNC", None) if sys.platform == "darwin" else None


class DurabilityError(OSError):
    """A full flush to stable storage failed, so the write can't be treated as durable."""


def full_fsync(fd: int) -> None:
    """Flush ``fd`` to stable storage (``F_FULLFSYNC`` on macOS).

    On macOS a failed ``F_FULLFSYNC`` is an error, never a silent fall back
    to plain ``fsync`` (which doesn't flush the drive's cache): D9's
    guarantee depends on the full flush, so the write fails closed. The
    supported location is a local APFS volume, where it works (Phase 0
    check B).
    """

    if _FULLFSYNC is not None:
        try:
            fcntl.fcntl(fd, _FULLFSYNC)
        except OSError as error:
            raise DurabilityError(
                error.errno,
                f"F_FULLFSYNC failed ({error.strerror}); this write can't be made durable here. "
                "Canon writes need a local APFS volume.",
            ) from error
        return
    os.fsync(fd)


def fsync_dir(path: Path) -> None:
    """Flush a folder, so renames and new or removed entries in it are durable."""

    fd = os.open(path, os.O_RDONLY)
    try:
        full_fsync(fd)
    finally:
        os.close(fd)


def write_bytes_durably(path: Path, data: bytes, *, mode: int = 0o644, prefix: str = ".durable-") -> None:
    """Write a file in place of ``path`` in one step, then make it durable.

    Writes a temp file in the same folder, flushes it, renames it over
    ``path``, then flushes the folder.
    """

    path = Path(path)
    fd, temp_name = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            full_fsync(handle.fileno())
        os.chmod(temp_name, mode)
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    fsync_dir(path.parent)


def write_new_file(path: Path, data: bytes) -> None:
    """Create a new file (no rename) and flush it. Its folder is flushed separately."""

    with open(path, "xb") as handle:
        handle.write(data)
        handle.flush()
        full_fsync(handle.fileno())
