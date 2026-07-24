"""Git-backed Canon revision browsing and diffing (v0.32.0 -- "Visual
Build Explorer": "diff Canon revisions").

`knowledge/` is a real, git-tracked directory in every Foundation this
app has ever run against -- so "which entity.yaml files changed
between two points in time" is answered by asking git directly, not
by `numeria_forge` or any Studio-side bookkeeping of its own (unlike
`BuildHistoryEntry` in `compiler_service.py`, which Studio *does* have
to track itself, since "which of my own compiles succeeded" isn't
something git knows about).

Every git invocation here is read-only (`log`, `diff`) -- nothing in
this module writes to the repository. Uses `subprocess.run` with an
argument list (never `shell=True`), so there is no shell-injection
surface; `_validate_ref` additionally rejects anything that isn't
plausible git-ref syntax or that starts with `-` (which could
otherwise be interpreted as a git option rather than a ref).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from app.core import repository_root
from app.models.build_explorer import (
    CanonDiffFileChange,
    CanonDiffResponse,
    CanonRevision,
)


_REF_PATTERN = re.compile(r"^[A-Za-z0-9._/\-]+$")

_STATUS_NAMES = {
    "A": "added",
    "M": "modified",
    "D": "deleted",
    "R": "renamed",
    "C": "copied",
}

_FIELD_SEPARATOR = "\x1f"


class InvalidRefError(ValueError):
    """A `from_ref`/`to_ref` that isn't plausible git-ref syntax."""


def _validate_ref(ref: str) -> str:
    ref = ref.strip()

    if not ref or ref.startswith("-") or not _REF_PATTERN.match(ref):
        raise InvalidRefError(f"'{ref}' is not a valid git ref.")

    return ref


def _run_git(args: list[str], root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"git {' '.join(args)} failed: {exc}") from exc

    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed: {result.stderr.strip()}"
        )

    return result.stdout


class CanonHistoryService:
    def list_revisions(self, *, limit: int = 30) -> list[CanonRevision]:
        root = repository_root()

        try:
            output = _run_git(
                [
                    "log",
                    f"-{limit}",
                    "--date=iso-strict",
                    f"--pretty=format:%H{_FIELD_SEPARATOR}%h{_FIELD_SEPARATOR}"
                    f"%an{_FIELD_SEPARATOR}%ad{_FIELD_SEPARATOR}%s",
                    "--",
                    "knowledge",
                ],
                root,
            )
        except RuntimeError:
            # Best-effort, matching every other optional-input path in
            # this pipeline: a shallow clone, a repo with no history
            # touching knowledge/, or git itself being unavailable
            # should mean "no revisions to show," not a 500.
            return []

        revisions: list[CanonRevision] = []

        for line in output.splitlines():
            if not line.strip():
                continue

            parts = line.split(_FIELD_SEPARATOR)

            if len(parts) != 5:
                continue

            commit, short_commit, author, date, message = parts

            revisions.append(
                CanonRevision(
                    commit=commit,
                    short_commit=short_commit,
                    author=author,
                    date=date,
                    message=message,
                )
            )

        return revisions

    def diff(self, from_ref: str, to_ref: str) -> CanonDiffResponse:
        root = repository_root()
        from_ref = _validate_ref(from_ref)
        to_ref = _validate_ref(to_ref)

        name_status = _run_git(
            ["diff", "--name-status", from_ref, to_ref, "--", "knowledge"],
            root,
        )

        files: list[CanonDiffFileChange] = []

        for line in name_status.splitlines():
            if not line.strip():
                continue

            parts = line.split("\t")
            status = _STATUS_NAMES.get(parts[0][0], parts[0][0])
            path = parts[-1]

            file_diff = _run_git(
                ["diff", from_ref, to_ref, "--", path],
                root,
            )

            files.append(
                CanonDiffFileChange(status=status, path=path, diff=file_diff)
            )

        return CanonDiffResponse(from_ref=from_ref, to_ref=to_ref, files=files)


canon_history_service = CanonHistoryService()
