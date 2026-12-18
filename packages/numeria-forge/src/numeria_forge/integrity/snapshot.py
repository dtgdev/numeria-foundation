"""Read-only views of the Canon files at one point in time.

The validator, allocator and transaction checks all work on a
``Snapshot``: a mapping from repository-relative POSIX paths to file
bytes, limited to the Canon roots and the ``canon-integrity/`` folder.

* ``WorkingTreeSnapshot`` reads the files on disk.
* ``GitIndexSnapshot`` reads the effective staged snapshot: the Git
  index, which is ``HEAD`` with staged additions, modifications and
  deletions applied. Unstaged edits and untracked files are invisible
  to it (canon-write-integrity §6.2).
* ``GitRevisionSnapshot`` reads one commit's tree.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator, Mapping
from pathlib import Path

from numeria_forge.integrity.ledger import DEFAULT_CANON_NAME, integrity_directory_name

CANON_ROOT = DEFAULT_CANON_NAME
YAML_SUFFIXES = (".yaml", ".yml")


def is_scanned_path(relative: str, canon_name: str = DEFAULT_CANON_NAME) -> bool:
    if relative.startswith(f"{integrity_directory_name(canon_name)}/"):
        return relative.endswith(".tsv")
    return relative.startswith(f"{canon_name}/") and relative.endswith(YAML_SUFFIXES)


class UnreadableFile:
    """Placeholder for a file that exists but could not be read."""

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"UnreadableFile({self.reason!r})"


FileContent = bytes | UnreadableFile


class Snapshot(Mapping[str, FileContent]):
    description: str = "snapshot"

    def __init__(self, canon_name: str = DEFAULT_CANON_NAME) -> None:
        self._files: dict[str, FileContent] | None = None
        self.canon_name = canon_name

    def _load(self) -> dict[str, FileContent]:  # pragma: no cover - abstract
        raise NotImplementedError

    @property
    def files(self) -> dict[str, FileContent]:
        if self._files is None:
            self._files = self._load()
        return self._files

    def __getitem__(self, key: str) -> FileContent:
        return self.files[key]

    def __iter__(self) -> Iterator[str]:
        return iter(sorted(self.files))

    def __len__(self) -> int:
        return len(self.files)


class WorkingTreeSnapshot(Snapshot):
    def __init__(self, repository_root: Path, canon_name: str = DEFAULT_CANON_NAME) -> None:
        super().__init__(canon_name)
        self.repository_root = repository_root
        self.description = f"working tree at {repository_root}"

    def _load(self) -> dict[str, FileContent]:
        files: dict[str, FileContent] = {}
        for top in (self.canon_name, integrity_directory_name(self.canon_name)):
            base = self.repository_root / top
            if not base.is_dir():
                continue
            for directory, subdirectories, names in os.walk(base):
                subdirectories.sort()
                for name in sorted(names):
                    full = Path(directory) / name
                    relative = full.relative_to(self.repository_root).as_posix()
                    if not is_scanned_path(relative, self.canon_name):
                        continue
                    try:
                        files[relative] = full.read_bytes()
                    except OSError as error:
                        files[relative] = UnreadableFile(f"{type(error).__name__}: {error}")
        return files


def _git(repository_root: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    result = subprocess.run(
        ["git", "-C", str(repository_root), *args],
        input=input_bytes,
        capture_output=True,
        env=environment,
        check=True,
    )
    return result.stdout


def _read_blobs(repository_root: Path, entries: list[tuple[str, str]]) -> dict[str, FileContent]:
    """``entries`` are ``(path, blob_sha)`` pairs."""

    files: dict[str, FileContent] = {}
    if not entries:
        return files
    request = "".join(f"{sha}\n" for _, sha in entries).encode()
    output = _git(repository_root, "cat-file", "--batch", input_bytes=request)
    position = 0
    for path, sha in entries:
        newline = output.index(b"\n", position)
        header = output[position:newline].split()
        position = newline + 1
        if len(header) >= 2 and header[1] == b"missing":
            files[path] = UnreadableFile(f"Git object {sha} is missing")
            continue
        size = int(header[2])
        files[path] = output[position : position + size]
        position += size + 1
    return files


class GitIndexSnapshot(Snapshot):
    def __init__(self, repository_root: Path) -> None:
        super().__init__()
        self.repository_root = repository_root
        self.description = "Git index (staged snapshot)"

    def _load(self) -> dict[str, FileContent]:
        listing = _git(self.repository_root, "ls-files", "--stage", "-z")
        entries: list[tuple[str, str]] = []
        unmerged: set[str] = set()
        for record in listing.split(b"\0"):
            if not record:
                continue
            meta, path_bytes = record.split(b"\t", 1)
            mode, sha, stage = meta.split()
            path = path_bytes.decode()
            if mode == b"160000" or not is_scanned_path(path):
                continue
            if stage != b"0":
                # Unmerged path: report it rather than guessing a side.
                unmerged.add(path)
                continue
            entries.append((path, sha.decode()))
        files = _read_blobs(self.repository_root, entries)
        for path in unmerged:
            files[path] = UnreadableFile("Unmerged in the Git index (resolve the conflict first)")
        return files


class GitRevisionSnapshot(Snapshot):
    def __init__(self, repository_root: Path, revision: str) -> None:
        super().__init__()
        self.repository_root = repository_root
        self.revision = revision
        self.description = f"Git revision {revision}"

    def _load(self) -> dict[str, FileContent]:
        listing = _git(self.repository_root, "ls-tree", "-r", "-z", self.revision)
        entries: list[tuple[str, str]] = []
        for record in listing.split(b"\0"):
            if not record:
                continue
            meta, path_bytes = record.split(b"\t", 1)
            mode, kind, sha = meta.split()
            path = path_bytes.decode()
            if kind != b"blob" or not is_scanned_path(path):
                continue
            entries.append((path, sha.decode()))
        return _read_blobs(self.repository_root, entries)


class DictSnapshot(Snapshot):
    """An in-memory snapshot, used by transactions to check proposed changes."""

    def __init__(
        self,
        files: dict[str, FileContent],
        description: str = "proposed snapshot",
        canon_name: str = DEFAULT_CANON_NAME,
    ) -> None:
        super().__init__(canon_name)
        self._files = dict(files)
        self.description = description

    def _load(self) -> dict[str, FileContent]:  # pragma: no cover - always preloaded
        return {}
