"""The integrity baseline of verified, pre-existing findings (§7).

Lives at ``canon-integrity/baseline.tsv``. Lines starting with ``#`` are
comments. Every other line is one exact exemption::

    <code>\\t<id>\\t<path>[;<path>...]\\t<fingerprint>

An entry exempts only the finding with that exact code, ID, path list
and fingerprint (a hash over the involved files' contents). If any of
those files change, the fingerprint no longer matches and the finding
becomes blocking again. Wildcards and empty fields are rejected.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from numeria_forge.integrity.ledger import DEFAULT_CANON_NAME, INTEGRITY_DIRECTORY_NAME, integrity_directory_name

BASELINE_FILENAME = "baseline.tsv"
BASELINE_PATH = f"{INTEGRITY_DIRECTORY_NAME}/{BASELINE_FILENAME}"


def baseline_relative_path(canon_name: str = DEFAULT_CANON_NAME) -> str:
    return f"{integrity_directory_name(canon_name)}/{BASELINE_FILENAME}"
_FINGERPRINT = re.compile(r"^[0-9a-f]{64}$")
_WILDCARD = re.compile(r"[*?\[\]]")


@dataclass(frozen=True)
class BaselineEntry:
    code: str
    canon_id: str
    paths: tuple[str, ...]
    fingerprint: str

    def line(self) -> str:
        return "\t".join([self.code, self.canon_id, ";".join(self.paths), self.fingerprint])


@dataclass
class Baseline:
    entries: list[BaselineEntry] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def parse_baseline(text: str) -> Baseline:
    baseline = Baseline()
    seen: set[tuple[str, str, tuple[str, ...]]] = set()
    for line_number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.startswith("#"):
            continue
        parts = raw.split("\t")
        if len(parts) != 4:
            baseline.problems.append(f"Line {line_number}: expected four tab-separated fields.")
            continue
        code, canon_id, path_field, fingerprint = parts
        paths = tuple(p for p in path_field.split(";") if p)
        if not code or not paths or not _FINGERPRINT.match(fingerprint):
            baseline.problems.append(f"Line {line_number}: empty code, empty paths or bad fingerprint.")
            continue
        if any(_WILDCARD.search(value) for value in (code, canon_id, *paths)):
            baseline.problems.append(f"Line {line_number}: wildcards are not allowed.")
            continue
        if list(paths) != sorted(paths):
            baseline.problems.append(f"Line {line_number}: paths must be sorted.")
            continue
        key = (code, canon_id, paths)
        if key in seen:
            baseline.problems.append(f"Line {line_number}: duplicate entry.")
            continue
        seen.add(key)
        baseline.entries.append(BaselineEntry(code, canon_id, paths, fingerprint))
    return baseline


def render_baseline(entries: list[BaselineEntry], header: list[str]) -> str:
    lines = list(header)
    lines.extend(e.line() for e in sorted(entries, key=lambda e: (e.code, e.canon_id, e.paths)))
    return "\n".join(lines) + "\n"
