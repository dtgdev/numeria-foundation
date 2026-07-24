"""SHA-256 checksums for published artifacts (v0.23.0 -- section 8,
"Determinism, Integrity, and Provenance").

`sha256_of_file` hashes bytes already sitting on disk -- never the
in-memory string a publisher is about to write -- so "checksum
calculation occurs only after successful file closure" (the spec's
determinism requirement #6) holds by construction: there is no code
path that computes a checksum before `write_atomic` has returned.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

_CHUNK_SIZE = 65536


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK_SIZE), b""):
            digest.update(chunk)

    return digest.hexdigest()
