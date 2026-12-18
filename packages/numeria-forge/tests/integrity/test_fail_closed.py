"""Fail-closed regressions from the 2026-12-14 owner review.

1. An ID lookup whose scan of the Canon is incomplete (an unreadable
   ``entity.yaml`` or directory) is refused, never treated as unique.
2. A write that changes or resolves a baselined finding is refused,
   because the baseline entry no longer matches exactly.

Synthetic ``FIX-`` roots under ``tmp_path`` only.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from numeria_forge.integrity import (
    CanonScanIncompleteError,
    CanonWrite,
    CanonWriteRejected,
    resolve_record_path,
    update_record_file,
)
from numeria_forge.integrity.baseline import BaselineEntry, render_baseline
from numeria_forge.integrity.snapshot import WorkingTreeSnapshot
from numeria_forge.integrity.validator import validate

from integrity_helpers import entity_yaml, relationship_yaml, snapshot_bytes, write_entity

# -- 1. incomplete lookups ------------------------------------------------


def _make_unreadable(monkeypatch, target: Path) -> None:
    """Simulate a permission error on one file (tests may run as root)."""

    real_read_bytes = Path.read_bytes

    def read_bytes(self: Path) -> bytes:
        if self == target:
            raise PermissionError(13, "Permission denied", str(self))
        return real_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)


def test_lookup_refuses_when_an_entity_file_is_unreadable(basic_root: Path, monkeypatch) -> None:
    knowledge = basic_root / "knowledge"
    hidden = write_entity(basic_root, "characters", "FIX-CHR-000001", "ada-hidden", "type: Character\nname: Ada\n")
    _make_unreadable(monkeypatch, hidden)

    with pytest.raises(CanonScanIncompleteError) as caught:
        resolve_record_path(knowledge, "FIX-CHR-000001")
    assert caught.value.paths == [hidden]
    assert "couldn't be read" in str(caught.value)


def test_edit_is_refused_and_nothing_written_when_scan_is_incomplete(basic_root: Path, monkeypatch) -> None:
    knowledge = basic_root / "knowledge"
    target = knowledge / "characters" / "FIX-CHR-000001-ada" / "entity.yaml"
    hidden = write_entity(basic_root, "characters", "FIX-CHR-000009", "unreadable", "type: Character\n")
    before = snapshot_bytes(basic_root)
    _make_unreadable(monkeypatch, hidden)

    with pytest.raises(CanonScanIncompleteError):
        update_record_file(target, entity_yaml("FIX-CHR-000001", "Character", "Ada Edited"), canon_id="FIX-CHR-000001")
    monkeypatch.undo()
    assert snapshot_bytes(basic_root) == before


def test_lookup_refuses_when_a_directory_is_unreadable(basic_root: Path, monkeypatch) -> None:
    knowledge = basic_root / "knowledge"
    blocked = knowledge / "characters"
    real_scandir = os.scandir

    def scandir(path=".", *args, **kwargs):
        if Path(os.fsdecode(path)) == blocked:
            raise PermissionError(13, "Permission denied", os.fsdecode(path))
        return real_scandir(path, *args, **kwargs)

    monkeypatch.setattr(os, "scandir", scandir)
    with pytest.raises(CanonScanIncompleteError) as caught:
        resolve_record_path(knowledge, "FIX-LOC-000001")
    assert caught.value.paths == [blocked]


def test_lookup_refuses_an_entity_path_that_is_a_directory(basic_root: Path) -> None:
    knowledge = basic_root / "knowledge"
    odd = knowledge / "characters" / "FIX-CHR-000010-odd" / "entity.yaml"
    odd.mkdir(parents=True)
    with pytest.raises(CanonScanIncompleteError):
        resolve_record_path(knowledge, "FIX-CHR-000001")


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignores file permissions")
def test_lookup_refuses_a_real_permission_denied_file(basic_root: Path) -> None:
    knowledge = basic_root / "knowledge"
    hidden = write_entity(basic_root, "characters", "FIX-CHR-000001", "ada-locked", "type: Character\n")
    hidden.chmod(0)
    try:
        with pytest.raises(CanonScanIncompleteError):
            resolve_record_path(knowledge, "FIX-CHR-000001")
    finally:
        hidden.chmod(0o644)


def test_readable_tree_still_resolves(basic_root: Path) -> None:
    path = resolve_record_path(basic_root / "knowledge", "FIX-CHR-000001")
    assert path.parent.name == "FIX-CHR-000001-ada"


# -- 2. baselined findings ------------------------------------------------


def _baselined_duplicate_relationship(root: Path) -> Path:
    """A second LIVES_AT Ada -> Hill relationship, reserved and baselined."""

    knowledge = root / "knowledge"
    twin = knowledge / "relationships" / "FIX-REL-000003-ada-lives-at-hill-again" / "entity.yaml"
    twin.parent.mkdir(parents=True)
    twin.write_text(relationship_yaml("FIX-REL-000003", "LIVES_AT", "FIX-CHR-000001", "FIX-LOC-000001"))
    ledger = root / "canon-integrity" / "ledger.tsv"
    lines = ledger.read_text().splitlines()
    lines.append("FIX-REL\tFIX-REL-000003\tseed-test")
    ledger.write_text("\n".join([lines[0]] + sorted(lines[1:])) + "\n")

    report = validate(WorkingTreeSnapshot(root))
    duplicate = next(f for f in report.new_blocking if f.code == "canon.duplicate-relationship")
    (root / "canon-integrity" / "baseline.tsv").write_text(
        render_baseline(
            [BaselineEntry(duplicate.code, duplicate.canon_id, duplicate.paths, duplicate.fingerprint)],
            ["# test baseline"],
        )
    )
    assert validate(WorkingTreeSnapshot(root)).passed
    return twin


def _rejected_codes(error: CanonWriteRejected) -> set[str]:
    return {f.code for f in error.findings}


def test_editing_a_baselined_record_is_refused(basic_root: Path) -> None:
    twin = _baselined_duplicate_relationship(basic_root)
    before = snapshot_bytes(basic_root)

    with pytest.raises(CanonWriteRejected) as caught:
        update_record_file(twin, twin.read_text() + "notes: edited\n", canon_id="FIX-REL-000003")
    assert {"canon.duplicate-relationship", "baseline.stale-entry"} <= _rejected_codes(caught.value)
    assert snapshot_bytes(basic_root) == before


def test_editing_the_other_record_of_a_baselined_finding_is_refused(basic_root: Path) -> None:
    _baselined_duplicate_relationship(basic_root)
    original = basic_root / "knowledge" / "relationships" / "FIX-REL-000001-ada-lives-at-hill" / "entity.yaml"
    before = snapshot_bytes(basic_root)

    with pytest.raises(CanonWriteRejected) as caught:
        update_record_file(original, original.read_text() + "notes: edited\n", canon_id="FIX-REL-000001")
    assert "baseline.stale-entry" in _rejected_codes(caught.value)
    assert snapshot_bytes(basic_root) == before


def test_resolving_a_baselined_finding_through_a_write_is_refused(basic_root: Path) -> None:
    """Fixing it still changes the baseline's exact match: the owner
    removes the entry deliberately, in the same change."""

    twin = _baselined_duplicate_relationship(basic_root)
    before = snapshot_bytes(basic_root)

    with pytest.raises(CanonWriteRejected) as caught:
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.remove_tree(twin.parent)
    assert _rejected_codes(caught.value) == {"baseline.stale-entry"}
    assert snapshot_bytes(basic_root) == before


def test_unrelated_write_with_an_exact_baseline_succeeds(basic_root: Path) -> None:
    _baselined_duplicate_relationship(basic_root)
    knowledge = basic_root / "knowledge"
    with CanonWrite(knowledge, id_prefix="FIX") as write:
        char_id = write.allocate_for_type("Character")
        write.create_file(knowledge / "characters" / f"{char_id}-cy" / "entity.yaml", entity_yaml(char_id, "Character", "Cy"))
    assert validate(WorkingTreeSnapshot(basic_root)).passed


def test_already_stale_baseline_does_not_block_an_unrelated_write(basic_root: Path) -> None:
    """A stale entry that predates the write is reported by the validator,
    hook and CI; it doesn't block writes that don't touch it."""

    twin = _baselined_duplicate_relationship(basic_root)
    twin.write_text(twin.read_text() + "notes: edited outside the Studio\n")
    assert "baseline.stale-entry" in {f.code for f in validate(WorkingTreeSnapshot(basic_root)).new_blocking}

    knowledge = basic_root / "knowledge"
    with CanonWrite(knowledge, id_prefix="FIX") as write:
        char_id = write.allocate_for_type("Character")
        write.create_file(knowledge / "characters" / f"{char_id}-dee" / "entity.yaml", entity_yaml(char_id, "Character", "Dee"))
    assert (knowledge / "characters" / f"{char_id}-dee" / "entity.yaml").is_file()


def test_editing_records_behind_an_already_stale_entry_is_refused(basic_root: Path) -> None:
    twin = _baselined_duplicate_relationship(basic_root)
    twin.write_text(twin.read_text() + "notes: edited outside the Studio\n")
    before = snapshot_bytes(basic_root)

    with pytest.raises(CanonWriteRejected) as caught:
        update_record_file(twin, twin.read_text() + "more: edits\n", canon_id="FIX-REL-000003")
    assert "baseline.stale-entry" in _rejected_codes(caught.value)
    assert snapshot_bytes(basic_root) == before
