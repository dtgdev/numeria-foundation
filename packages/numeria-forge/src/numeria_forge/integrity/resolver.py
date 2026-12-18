"""Resolve a Canon ID to exactly one record file (gap G3).

Every edit path resolves its target through ``resolve_record_path``. An
ID declared by more than one ``entity.yaml`` is ambiguous: the edit is
refused, and no file is chosen (canon-write-integrity §5.1.6).

The lookup fails closed: if any ``entity.yaml`` or directory under the
Canon root can't be read, the scan is incomplete -- an unreadable file
might declare the same ID -- so the lookup is refused rather than
treating the readable match as unique.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

ENTITY_FILENAME = "entity.yaml"
_TOP_LEVEL_ID = re.compile(rb"^id:[ \t]*[\"']?([^\"'\s#]+)", re.MULTILINE)


class CanonIdError(LookupError):
    def __init__(self, canon_id: str, paths: list[Path], message: str) -> None:
        super().__init__(message)
        self.canon_id = canon_id
        self.paths = paths


class CanonIdNotFoundError(CanonIdError):
    def __init__(self, canon_id: str) -> None:
        super().__init__(canon_id, [], f"No Canon record declares {canon_id}.")


class AmbiguousCanonIdError(CanonIdError):
    def __init__(self, canon_id: str, paths: list[Path]) -> None:
        listed = ", ".join(str(p) for p in paths)
        super().__init__(
            canon_id,
            paths,
            f"{canon_id} is declared by {len(paths)} files ({listed}); "
            "refusing to choose one. Resolve the duplicate ID first.",
        )


class CanonScanIncompleteError(CanonIdError):
    """Part of the Canon couldn't be read, so uniqueness can't be proven."""

    def __init__(self, canon_id: str, unreadable: list[Path]) -> None:
        listed = ", ".join(str(p) for p in unreadable)
        super().__init__(
            canon_id,
            unreadable,
            f"Can't look up {canon_id}: {len(unreadable)} Canon path(s) couldn't be read "
            f"({listed}), and any of them might declare the same ID. "
            "Refusing the lookup until every file is readable.",
        )


def declared_paths(knowledge_root: Path, canon_id: str) -> list[Path]:
    """Every ``entity.yaml`` under ``knowledge_root`` whose top-level ``id`` is ``canon_id``.

    Raises ``CanonScanIncompleteError`` if any ``entity.yaml`` or
    directory under ``knowledge_root`` can't be read.
    """

    wanted = canon_id.encode()
    matches: list[Path] = []
    unreadable: list[Path] = []

    def walk_error(error: OSError) -> None:
        unreadable.append(Path(error.filename) if error.filename else Path(knowledge_root))

    for directory, subdirectories, names in os.walk(knowledge_root, onerror=walk_error):
        subdirectories.sort()
        if ENTITY_FILENAME not in names and ENTITY_FILENAME not in subdirectories:
            continue
        path = Path(directory) / ENTITY_FILENAME
        try:
            content = path.read_bytes()
        except OSError:
            unreadable.append(path)
            continue
        match = _TOP_LEVEL_ID.search(content)
        if match is not None and match.group(1) == wanted:
            matches.append(path)
    if unreadable:
        raise CanonScanIncompleteError(canon_id, sorted(set(unreadable)))
    return sorted(matches)


def resolve_record_path(knowledge_root: Path, canon_id: str) -> Path:
    """The single ``entity.yaml`` that declares ``canon_id``.

    Raises ``CanonIdNotFoundError``, ``AmbiguousCanonIdError`` or
    ``CanonScanIncompleteError``.
    """

    paths = declared_paths(knowledge_root, canon_id)
    if not paths:
        raise CanonIdNotFoundError(canon_id)
    if len(paths) > 1:
        raise AmbiguousCanonIdError(canon_id, paths)
    return paths[0]


def assert_unambiguous(knowledge_root: Path, canon_id: str, source_path: Path | None = None) -> Path:
    """Refuse an edit whose target ID is declared by more than one file.

    Edit paths that already hold a loaded record (with its
    ``source_path``) call this before writing. When ``source_path`` is
    given it must be the one declaring file.
    """

    path = resolve_record_path(knowledge_root, canon_id)
    if source_path is not None and Path(source_path).resolve() != path.resolve():
        raise AmbiguousCanonIdError(canon_id, sorted({path, Path(source_path)}))
    return path
