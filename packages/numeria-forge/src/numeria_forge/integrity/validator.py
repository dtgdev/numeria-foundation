"""Repository-wide Canon integrity validator (canon-write-integrity §6, §7).

``validate(snapshot)`` returns every finding in one snapshot of the
Canon roots plus the ``canon-integrity/`` ledger and baseline. Findings
have stable codes and sorted paths. A blocking finding that exactly
matches a baseline entry is reported as known, not as new.
"""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from numeria_forge.integrity.baseline import Baseline, baseline_relative_path, parse_baseline
from numeria_forge.integrity.ids import id_prefix_of_directory, parse_id
from numeria_forge.integrity.index import (
    CanonIndex,
    build_index,
    relationship_identity,
)
from numeria_forge.integrity.ledger import (
    DEFAULT_CANON_NAME,
    INTEGRITY_DIRECTORY_NAME,
    LEDGER_FILENAME,
    integrity_directory_name,
    parse_ledger,
)
from numeria_forge.integrity.snapshot import Snapshot, UnreadableFile

LEDGER_PATH = f"{INTEGRITY_DIRECTORY_NAME}/{LEDGER_FILENAME}"


def ledger_relative_path(canon_name: str = DEFAULT_CANON_NAME) -> str:
    return f"{integrity_directory_name(canon_name)}/{LEDGER_FILENAME}"

BLOCKING = "blocking"
INFO = "info"

# Finding codes. Keep these stable: baseline entries refer to them.
DUPLICATE_ID = "canon.duplicate-id"
DUPLICATE_RELATIONSHIP_ID = "canon.duplicate-relationship-id"
DUPLICATE_RELATIONSHIP = "canon.duplicate-relationship"
ENDPOINT_MISSING_FIELD = "canon.relationship-endpoint-missing"
ENDPOINT_NOT_FOUND = "canon.relationship-endpoint-not-found"
ENDPOINT_AMBIGUOUS = "canon.relationship-endpoint-ambiguous"
ID_PATH_MISMATCH = "canon.id-path-mismatch"
MALFORMED_ID = "canon.malformed-id"
NON_CANONICAL_TYPE = "canon.non-canonical-relationship-type"
LEGACY_DECLARATION = "canon.legacy-id-declaration"
LEDGER_MISSING = "ledger.missing"
LEDGER_MALFORMED = "ledger.malformed"
LEDGER_DUPLICATE = "ledger.duplicate-reservation"
LEDGER_UNRESERVED = "ledger.unreserved-id"
BASELINE_INVALID = "baseline.invalid-entry"
BASELINE_STALE = "baseline.stale-entry"
INCOMPLETE_WRITE = "canon.incomplete-write"
ORPHAN_MEDIA = "canon.orphan-media"


@dataclass
class Finding:
    code: str
    severity: str
    canon_id: str
    paths: tuple[str, ...]
    message: str
    fingerprint: str = ""
    baselined: bool = False

    @property
    def is_new_blocking(self) -> bool:
        return self.severity == BLOCKING and not self.baselined

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "severity": self.severity,
            "id": self.canon_id,
            "paths": list(self.paths),
            "message": self.message,
            "fingerprint": self.fingerprint,
            "baselined": self.baselined,
        }


@dataclass
class ValidationReport:
    source: str
    findings: list[Finding] = field(default_factory=list)
    record_count: int = 0
    relationship_count: int = 0

    @property
    def new_blocking(self) -> list[Finding]:
        return [f for f in self.findings if f.is_new_blocking]

    @property
    def known(self) -> list[Finding]:
        return [f for f in self.findings if f.baselined]

    @property
    def passed(self) -> bool:
        return not self.new_blocking


def _fingerprint(snapshot: Snapshot, code: str, canon_id: str, paths: tuple[str, ...]) -> str:
    digest = hashlib.sha256()
    digest.update(f"{code}\0{canon_id}\0".encode())
    for path in paths:
        digest.update(path.encode() + b"\0")
        content = snapshot.get(path)
        if isinstance(content, bytes):
            digest.update(content)
        elif isinstance(content, UnreadableFile):
            digest.update(b"<unreadable>")
        digest.update(b"\0")
    return digest.hexdigest()


def _check_records(index: CanonIndex, add) -> None:
    by_id = index.paths_by_id()
    relationship_paths = {r.path for r in index.relationships}

    for canon_id, paths in sorted(by_id.items()):
        if parse_id(canon_id) is None:
            for path in paths:
                add(MALFORMED_ID, BLOCKING, canon_id, (path,), "ID is not in the NUM-XXX-000000 form.")
        if len(paths) > 1:
            code = (
                DUPLICATE_RELATIONSHIP_ID
                if all(p in relationship_paths for p in paths)
                else DUPLICATE_ID
            )
            add(code, BLOCKING, canon_id, tuple(paths), f"{len(paths)} files declare this ID.")

    for record in index.records:
        folder = PurePosixPath(record.path).parent.name
        folder_id = id_prefix_of_directory(folder)
        if folder_id is not None and folder_id != record.canon_id:
            add(
                ID_PATH_MISMATCH,
                BLOCKING,
                record.canon_id,
                (record.path,),
                f"Folder name starts with {folder_id}, but the file declares {record.canon_id}.",
            )


def _check_relationships(index: CanonIndex, add) -> None:
    by_id = index.paths_by_id()
    identities: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    ids_for_identity: dict[tuple[str, str, str], list[str]] = defaultdict(list)

    for rel in index.relationships:
        if rel.source is None or rel.target is None:
            add(ENDPOINT_MISSING_FIELD, BLOCKING, rel.canon_id, (rel.path,), "Missing source.id or target.id.")
            continue
        for role, endpoint in (("source", rel.source), ("target", rel.target)):
            matches = by_id.get(endpoint, [])
            if not matches:
                add(
                    ENDPOINT_NOT_FOUND,
                    BLOCKING,
                    rel.canon_id,
                    (rel.path,),
                    f"{role} {endpoint!r} is not declared by any record (IDs are compared exactly).",
                )
            elif len(matches) > 1:
                add(
                    ENDPOINT_AMBIGUOUS,
                    BLOCKING,
                    rel.canon_id,
                    tuple(sorted([rel.path, *matches])),
                    f"{role} {endpoint} is declared by {len(matches)} files.",
                )

        key = relationship_identity(rel.type, rel.source, rel.target)
        identities[key].append(rel.path)
        ids_for_identity[key].append(rel.canon_id)

        canonical = index.canonical_relationship_types.get(rel.type.strip().casefold())
        if canonical is not None and rel.type != canonical:
            add(
                NON_CANONICAL_TYPE,
                BLOCKING,
                rel.canon_id,
                (rel.path,),
                f"Type {rel.type!r} should be written {canonical!r}.",
            )

    for key, paths in sorted(identities.items()):
        if len(paths) > 1:
            ids = sorted(set(ids_for_identity[key]))
            add(
                DUPLICATE_RELATIONSHIP,
                BLOCKING,
                ",".join(ids),
                tuple(sorted(paths)),
                f"Same relationship ({key[0]}: {key[1]} -> {key[2]}) in {len(paths)} files.",
            )


def _check_legacy(index: CanonIndex, add) -> None:
    by_id = index.paths_by_id()
    for legacy in sorted(index.legacy_declarations, key=lambda r: (r.canon_id, r.path)):
        others = by_id.get(legacy.canon_id, [])
        note = (
            f" Same ID as {', '.join(others)}." if others else ""
        )
        add(
            LEGACY_DECLARATION,
            INFO,
            legacy.canon_id,
            (legacy.path,),
            f"ID declared outside entity.yaml (not loaded by the Canon loaders).{note}",
        )


def _check_ledger(snapshot: Snapshot, index: CanonIndex, add) -> None:
    LEDGER_PATH = ledger_relative_path(snapshot.canon_name)  # noqa: N806
    content = snapshot.get(LEDGER_PATH)
    if content is None:
        add(LEDGER_MISSING, BLOCKING, "", (LEDGER_PATH,), "No reservation ledger in this snapshot.")
        return
    if isinstance(content, UnreadableFile):
        add(LEDGER_MALFORMED, BLOCKING, "", (LEDGER_PATH,), content.reason)
        return
    ledger = parse_ledger(content.decode("utf-8", errors="replace"))
    for problem in ledger.problems:
        add(
            LEDGER_MALFORMED,
            BLOCKING,
            "",
            (LEDGER_PATH,),
            f"Line {problem.line_number}: {problem.message}",
        )
    for canon_id, group in sorted(ledger.duplicate_reservations().items()):
        add(
            LEDGER_DUPLICATE,
            BLOCKING,
            canon_id,
            (LEDGER_PATH,),
            f"Reserved {len(group)} times (events: {', '.join(r.event for r in group)}).",
        )
    reserved = ledger.reserved_ids()
    declared = index.all_declared_ids()
    for canon_id in sorted(declared - reserved):
        if parse_id(canon_id) is None:
            continue
        paths = tuple(
            sorted(
                [r.path for r in index.records if r.canon_id == canon_id]
                + [r.path for r in index.legacy_declarations if r.canon_id == canon_id]
            )
        )
        add(
            LEDGER_UNRESERVED,
            BLOCKING,
            canon_id,
            paths,
            "ID is used but not reserved in the ledger; allocate IDs with the shared allocator.",
        )


def _apply_baseline(snapshot: Snapshot, findings: list[Finding], add) -> None:
    BASELINE_PATH = baseline_relative_path(snapshot.canon_name)  # noqa: N806
    content = snapshot.get(BASELINE_PATH)
    if content is None:
        return
    if isinstance(content, UnreadableFile):
        add(BASELINE_INVALID, BLOCKING, "", (BASELINE_PATH,), content.reason)
        return
    baseline: Baseline = parse_baseline(content.decode("utf-8", errors="replace"))
    for problem in baseline.problems:
        add(BASELINE_INVALID, BLOCKING, "", (BASELINE_PATH,), problem)

    by_key = {(f.code, f.canon_id, f.paths): f for f in findings}
    for entry in baseline.entries:
        finding = by_key.get((entry.code, entry.canon_id, entry.paths))
        if finding is None or finding.fingerprint != entry.fingerprint:
            add(
                BASELINE_STALE,
                BLOCKING,
                entry.canon_id,
                (BASELINE_PATH,),
                (
                    f"Baseline entry {entry.code} {entry.canon_id} ({', '.join(entry.paths)}) "
                    "no longer matches a current "
                    "finding exactly. If the problem was fixed, remove the entry; if the "
                    "records changed, review the finding and update the entry deliberately."
                ),
            )
            continue
        finding.baselined = True


def _check_orphan_media(snapshot: Snapshot, add) -> None:
    """A6: a media file in a Canon folder that has no ``entity.yaml``.

    Generated and uploaded media are written in the same ``CanonWrite`` as
    their record, so a media file with no record beside it was left by an
    older or interrupted writer. Reported as information (it doesn't block
    commits); nothing is deleted.
    """

    from numeria_forge.integrity.snapshot import WorkingTreeSnapshot
    from numeria_forge.integrity.writer import MEDIA_SUFFIXES

    if not isinstance(snapshot, WorkingTreeSnapshot):
        return
    root = snapshot.repository_root / snapshot.canon_name
    if not root.is_dir():
        return
    for directory, folders, files in os.walk(root, followlinks=False):
        folders[:] = sorted(f for f in folders if not f.startswith("."))
        if "entity.yaml" in files:
            continue
        for name in sorted(files):
            if Path(name).suffix.lower() not in MEDIA_SUFFIXES:
                continue
            relative = (Path(directory) / name).relative_to(snapshot.repository_root).as_posix()
            add(
                ORPHAN_MEDIA,
                INFO,
                "",
                (relative,),
                "Media file with no record (entity.yaml) beside it, probably left by an interrupted "
                "or older write. Review it; nothing was deleted.",
            )


def _check_incomplete_writes(snapshot: Snapshot, add) -> None:
    """D9: a journal left on disk means a Canon write was interrupted.

    Checked on disk for the working tree and for the staged snapshot (the
    pre-commit hook), so a half-applied write can't be committed
    unnoticed. Not for a historical revision.
    """

    from numeria_forge.integrity.journal import journal_files
    from numeria_forge.integrity.ledger import integrity_directory_name
    from numeria_forge.integrity.snapshot import GitIndexSnapshot, WorkingTreeSnapshot

    if not isinstance(snapshot, (WorkingTreeSnapshot, GitIndexSnapshot)):
        return
    for path in journal_files(snapshot.repository_root, snapshot.canon_name):
        relative = f"{integrity_directory_name(snapshot.canon_name)}/.journal/{path.name}"
        add(
            INCOMPLETE_WRITE,
            BLOCKING,
            "",
            (relative,),
            "A Canon write was interrupted and hasn't been recovered. Run `forge integrity recover` "
            "(or start the Studio backend) to finish or roll it back before committing.",
        )


def validate(snapshot: Snapshot, *, check_media: bool = False) -> ValidationReport:
    """``check_media``: also report media files on disk that no record owns
    (A6). Working tree only; used by ``forge integrity validate``."""

    index = build_index(snapshot)
    report = ValidationReport(
        source=snapshot.description,
        record_count=len(index.records),
        relationship_count=len(index.relationships),
    )
    findings: list[Finding] = []

    def add(code: str, severity: str, canon_id: str, paths: tuple[str, ...], message: str) -> None:
        findings.append(
            Finding(code, severity, canon_id, paths, message, _fingerprint(snapshot, code, canon_id, paths))
        )

    for problem in index.problems:
        add(problem.code, BLOCKING, "", (problem.path,), problem.message)
    _check_records(index, add)
    _check_relationships(index, add)
    _check_legacy(index, add)
    _check_ledger(snapshot, index, add)

    baseline_findings: list[Finding] = []

    def add_baseline(code: str, severity: str, canon_id: str, paths: tuple[str, ...], message: str) -> None:
        baseline_findings.append(
            Finding(code, severity, canon_id, paths, message, _fingerprint(snapshot, code, canon_id, paths))
        )

    _check_incomplete_writes(snapshot, add)
    if check_media:
        _check_orphan_media(snapshot, add)
    _apply_baseline(snapshot, findings, add_baseline)
    findings.extend(baseline_findings)

    report.findings = sorted(findings, key=lambda f: (f.severity != BLOCKING, f.code, f.canon_id, f.paths))
    return report
