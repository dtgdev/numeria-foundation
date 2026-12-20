"""Canon write integrity: ID reservation ledger, shared allocator,
cross-process lock, all-or-nothing writes, unambiguous record lookup and
the repository-wide validator (canon-write-integrity spec)."""

from numeria_forge.integrity.journal import CommitOutcomeUnknown, IncompleteWriteError, recover_incomplete_writes
from numeria_forge.integrity.ledger import LedgerError
from numeria_forge.integrity.lock import CanonLockTimeout, canon_read_lock, canon_write_lock
from numeria_forge.integrity.resolver import (
    AmbiguousCanonIdError,
    CanonIdError,
    CanonIdNotFoundError,
    CanonScanIncompleteError,
    assert_unambiguous,
    resolve_record_path,
)
from numeria_forge.integrity.writer import (
    CanonWrite,
    CanonWriteRejected,
    CanonWriteRequired,
    EventLabelAlreadyUsed,
    active_write,
    open_canon_write,
    reserve_explicit_or_allocate,
    reserve_ids,
    update_record_file,
)
from numeria_forge.canon_access import CanonAccessNotConfigured

__all__ = [
    "AmbiguousCanonIdError",
    "CanonAccessNotConfigured",
    "CanonIdError",
    "CanonIdNotFoundError",
    "CanonLockTimeout",
    "CanonScanIncompleteError",
    "CanonWrite",
    "CommitOutcomeUnknown",
    "IncompleteWriteError",
    "recover_incomplete_writes",
    "CanonWriteRejected",
    "CanonWriteRequired",
    "EventLabelAlreadyUsed",
    "active_write",
    "open_canon_write",
    "LedgerError",
    "assert_unambiguous",
    "canon_read_lock",
    "canon_write_lock",
    "reserve_explicit_or_allocate",
    "reserve_ids",
    "resolve_record_path",
    "update_record_file",
]
