"""The Canon ID reservation ledger (canon-write-integrity §4).

The ledger lives at ``<repository>/canon-integrity/ledger.tsv``. It is
repository control metadata, not a Canon record.

Format:

* Lines starting with ``#`` are header comments (coverage, provenance).
  They come first and are kept as written.
* Every other line is one reservation: ``<namespace>\\t<id>\\t<event>``.
  ``event`` identifies the reservation event (the seed, or one
  allocation batch); a line is unique by its ID and event.
* Reservation lines are kept sorted by namespace, then ID number, then
  event. Lines may only be added. Existing lines are never edited or
  removed, so a reserved ID can never become available again.

The high-water mark of a namespace is the highest reserved number in it.
Two lines reserving the same ID are a validator finding
(``ledger.duplicate-reservation``), even if Git merged them without a
conflict.
"""

from __future__ import annotations

import os
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from numeria_forge.integrity.durable import fsync_dir, full_fsync
from numeria_forge.integrity.ids import NAMESPACE_PATTERN, parse_id

INTEGRITY_DIRECTORY_NAME = "canon-integrity"
LEDGER_FILENAME = "ledger.tsv"


class LedgerError(Exception):
    """The ledger is missing or can't be trusted."""


@dataclass(frozen=True, order=True)
class Reservation:
    namespace: str
    number: int
    canon_id: str
    event: str

    def line(self) -> str:
        return f"{self.namespace}\t{self.canon_id}\t{self.event}"


@dataclass
class LedgerProblem:
    line_number: int
    message: str
    text: str


@dataclass
class Ledger:
    header: list[str] = field(default_factory=list)
    reservations: list[Reservation] = field(default_factory=list)
    problems: list[LedgerProblem] = field(default_factory=list)

    # -- queries ---------------------------------------------------------

    def high_water_mark(self, namespace: str) -> int:
        return max((r.number for r in self.reservations if r.namespace == namespace), default=0)

    def reserved_ids(self) -> set[str]:
        return {r.canon_id for r in self.reservations}

    def reservations_for_event(self, event: str) -> list[Reservation]:
        return [r for r in self.reservations if r.event == event]

    def is_reserved(self, canon_id: str) -> bool:
        return any(r.canon_id == canon_id for r in self.reservations)

    def duplicate_reservations(self) -> dict[str, list[Reservation]]:
        by_id: dict[str, list[Reservation]] = defaultdict(list)
        for reservation in self.reservations:
            by_id[reservation.canon_id].append(reservation)
        return {canon_id: group for canon_id, group in by_id.items() if len(group) > 1}

    # -- serialisation ---------------------------------------------------

    def render(self) -> str:
        lines = list(self.header)
        lines.extend(r.line() for r in sorted(self.reservations))
        return "\n".join(lines) + "\n"


DEFAULT_CANON_NAME = "knowledge"


def integrity_directory_name(canon_name: str = DEFAULT_CANON_NAME) -> str:
    """``canon-integrity`` for the real ``knowledge/`` root.

    A Canon root with another folder name (a test or fixture root)
    gets its own ``.canon-integrity-<name>`` folder beside it, so roots
    that share a parent folder never share a ledger or lock.
    """

    if canon_name == DEFAULT_CANON_NAME:
        return INTEGRITY_DIRECTORY_NAME
    return f".{INTEGRITY_DIRECTORY_NAME}-{canon_name}"


def integrity_directory(repository_root: Path, canon_name: str = DEFAULT_CANON_NAME) -> Path:
    return repository_root / integrity_directory_name(canon_name)


def ledger_path(repository_root: Path, canon_name: str = DEFAULT_CANON_NAME) -> Path:
    return integrity_directory(repository_root, canon_name) / LEDGER_FILENAME


def parse_ledger(text: str) -> Ledger:
    ledger = Ledger()
    in_header = True
    for line_number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        if raw.startswith("#"):
            if in_header:
                ledger.header.append(raw)
            else:
                ledger.problems.append(
                    LedgerProblem(line_number, "Comment line after the first reservation.", raw)
                )
            continue
        in_header = False
        parts = raw.split("\t")
        if len(parts) != 3:
            ledger.problems.append(
                LedgerProblem(line_number, "Expected three tab-separated fields.", raw)
            )
            continue
        namespace, canon_id, event = parts
        parsed = parse_id(canon_id)
        if (
            parsed is None
            or parsed.namespace != namespace
            or not NAMESPACE_PATTERN.match(namespace)
            or not event.strip()
        ):
            ledger.problems.append(
                LedgerProblem(line_number, "Malformed reservation line.", raw)
            )
            continue
        ledger.reservations.append(Reservation(namespace, parsed.number, canon_id, event))

    # Reservations must already be in sorted order on disk.
    if ledger.reservations != sorted(ledger.reservations):
        ledger.problems.append(LedgerProblem(0, "Reservation lines are not sorted.", ""))
    return ledger


def read_ledger(repository_root: Path, canon_name: str = DEFAULT_CANON_NAME) -> Ledger:
    path = ledger_path(repository_root, canon_name)
    if not path.is_file():
        raise LedgerError(f"No reservation ledger at {path}.")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise LedgerError(f"The reservation ledger can't be read: {error}") from error
    return parse_ledger(text)


def write_ledger_atomically(
    repository_root: Path, ledger: Ledger, canon_name: str = DEFAULT_CANON_NAME
) -> None:
    """Replace the ledger file in one step. Callers must hold the write lock."""

    path = ledger_path(repository_root, canon_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".ledger.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(ledger.render())
            handle.flush()
            full_fsync(handle.fileno())
        os.chmod(temp_name, 0o644)
        os.replace(temp_name, path)
        fsync_dir(path.parent)  # D9: the rename itself is durable
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def append_reservations(
    repository_root: Path, new: list[Reservation], canon_name: str = DEFAULT_CANON_NAME
) -> None:
    """Add reservations to the ledger without changing existing lines.

    Callers must hold the write lock. Raises ``LedgerError`` if any new
    ID is already reserved, or the ledger has problems.
    """

    if not new:
        return
    ledger = read_ledger(repository_root, canon_name)
    if ledger.problems:
        raise LedgerError("The reservation ledger has problems; run `forge integrity validate`.")
    existing = ledger.reserved_ids()
    clash = sorted({r.canon_id for r in new} & existing)
    if clash:
        raise LedgerError(f"Already reserved: {', '.join(clash)}")
    if len({r.canon_id for r in new}) != len(new):
        raise LedgerError("The same ID appears twice in one reservation batch.")
    ledger.reservations.extend(new)
    write_ledger_atomically(repository_root, ledger, canon_name)
