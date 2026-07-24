"""Write a file atomically: temp file in the same directory, then
`os.replace` (v0.23.0 -- section 9, "Atomicity").

Deliberately a new, standalone helper rather than a change to
`numeria_forge.infrastructure.repository.RepositoryWriter` --
`RepositoryWriter.write` is used throughout the existing compiler
pipeline (`PublishGeneratedAssetsStage`, `PublishArtifactsStage`, ...)
with behavior pinned by many existing tests; this codebase's
"existing publisher APIs remain backward compatible" discipline (see
`docs/architecture/MULTI_PACKAGE_PUBLISHING.md`) means new atomicity
behavior is additive, scoped to the new package publishers that need
it, not a silent change to a shared writer every other stage already
depends on.

`os.replace` is atomic on both POSIX and Windows (unlike `os.rename`,
which is not atomic on Windows when the destination exists) -- the
temp file is created in the destination's own directory specifically
so the final `os.replace` is a same-filesystem rename, not a cross-
filesystem copy that could itself be interrupted midway.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def write_atomic(destination: Path, content: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)

    fd, temp_name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".tmp"
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)

        os.replace(temp_name, destination)
    except BaseException:
        if os.path.exists(temp_name):
            os.remove(temp_name)
        raise
