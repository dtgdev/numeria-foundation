"""Helpers for building synthetic FIX- Canon roots in integrity tests.

Every root is created under pytest's ``tmp_path`` (inside the OS temp
directory). ``make_root`` refuses any location inside a real
``knowledge/`` directory (canon-write-integrity §8.2).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

ONTOLOGY = """\
version: 1.0.0
relationship_types:
  LIVES_AT:
    source: Character
    target: Location
  PART_OF_BOOK:
    source: Scene
    target: Book
  FIX_LINK:
    source: Character
    target: Character
"""


def _assert_synthetic(root: Path) -> None:
    resolved = root.resolve()
    assert Path(tempfile.gettempdir()).resolve() in resolved.parents, resolved
    assert "knowledge" not in resolved.parts[:-1], f"refusing a root inside knowledge/: {resolved}"


def write_entity(root: Path, collection: str, canon_id: str, slug: str, body: str) -> Path:
    path = root / "knowledge" / collection / f"{canon_id}-{slug}" / "entity.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"id: {canon_id}\n{body}", encoding="utf-8")
    return path


def entity_yaml(canon_id: str, entity_type: str, name: str) -> str:
    return f"id: {canon_id}\ntype: {entity_type}\nname: {name}\nstatus: DRAFT\nversion: 0.1.0\n"


def relationship_yaml(canon_id: str, rel_type: str, source: str, target: str) -> str:
    return (
        f"id: {canon_id}\ntype: {rel_type}\nstatus: DRAFT\nversion: 0.1.0\n"
        f"source:\n  id: {source}\ntarget:\n  id: {target}\n"
    )


def write_ledger(root: Path, ids: list[str], event: str = "seed-test") -> None:
    from numeria_forge.integrity.ids import parse_id
    from numeria_forge.integrity.ledger import Ledger, Reservation, write_ledger_atomically

    ledger = Ledger(header=["# test ledger"])
    for canon_id in ids:
        parsed = parse_id(canon_id)
        assert parsed is not None, canon_id
        ledger.reservations.append(Reservation(parsed.namespace, parsed.number, canon_id, event))
    ledger.reservations.sort()
    write_ledger_atomically(root, ledger)


def snapshot_bytes(root: Path) -> dict[str, bytes]:
    """Every Canon and ledger file's bytes, for byte-for-byte comparisons."""

    out: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".write.lock" not in path.name:
            out[path.relative_to(root).as_posix()] = path.read_bytes()
    return out
