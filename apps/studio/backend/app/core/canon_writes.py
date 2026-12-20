"""Studio's entry points into the shared Canon write path (canon-write-integrity).

Every Studio service that creates or edits Canon records goes through
these helpers, so IDs come from the shared allocator and ledger, writes
are validated, locked and all-or-nothing, and edits refuse ambiguous IDs.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from pathlib import Path

from numeria_forge.integrity import (
    AmbiguousCanonIdError,
    CanonAccessNotConfigured,
    CanonIdNotFoundError,
    CanonLockTimeout,
    CanonScanIncompleteError,
    CanonWrite,
    CanonWriteRejected,
    CanonWriteRequired,
    LedgerError,
    open_canon_write,
    resolve_record_path,
    update_record_file,
)

from app.core import repository_root

# Integrity errors that routers must let through to the app's handlers
# (409/404/422/503) instead of wrapping them in a generic 500.
CANON_INTEGRITY_ERRORS = (
    CanonAccessNotConfigured,
    AmbiguousCanonIdError,
    CanonIdNotFoundError,
    CanonLockTimeout,
    CanonScanIncompleteError,
    CanonWriteRejected,
    CanonWriteRequired,
    LedgerError,
)


def canon_knowledge_root() -> Path:
    return repository_root() / "knowledge"


@contextlib.contextmanager
def studio_canon_write() -> Iterator[CanonWrite]:
    """One Studio Canon write (create, edit, or several at once)."""

    with open_canon_write(canon_knowledge_root()) as write:
        yield write


def rewrite_record(path: Path, content: str | bytes, canon_id: str | None) -> None:
    """Rewrite an existing record in place. Refuses an ID declared by more than one file."""

    update_record_file(path, content, canon_id=canon_id, knowledge_root=canon_knowledge_root())


def unique_record_path(canon_id: str) -> Path:
    """The one file declaring ``canon_id``; raises if missing, ambiguous, or if
    part of the Canon couldn't be read (so uniqueness can't be proven)."""

    return resolve_record_path(canon_knowledge_root(), canon_id)


def unique_record_in(collection: str, canon_id: str) -> Path:
    """The one ``entity.yaml`` in ``knowledge/<collection>/`` declaring ``canon_id``.

    Raises ``FileNotFoundError`` if none, and ``AmbiguousCanonIdError`` if
    the ID is declared by more than one file anywhere in the Canon.
    """

    try:
        path = unique_record_path(canon_id)
    except CanonIdNotFoundError as error:
        raise FileNotFoundError(f"{canon_id} not found.") from error
    if path.parent.parent.name != collection:
        raise FileNotFoundError(f"{canon_id} is not in {collection}/.")
    return path
