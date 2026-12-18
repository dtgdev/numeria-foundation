"""D8 (Studio Draft Lane): caller-supplied ledger event label, its guard,
and one companion file written inside the transaction. Synthetic FIX-
roots only."""

from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from numeria_forge.integrity import CanonWrite, CanonWriteRejected, EventLabelAlreadyUsed
from numeria_forge.integrity.ledger import read_ledger
from numeria_forge.integrity.snapshot import WorkingTreeSnapshot
from numeria_forge.integrity.validator import validate

from integrity_helpers import entity_yaml, relationship_yaml, snapshot_bytes


def _char_path(root: Path, canon_id: str, slug: str) -> Path:
    return root / "knowledge" / "characters" / f"{canon_id}-{slug}" / "entity.yaml"


def _promote_batch(root: Path, key: str, names: list[str], companion: Path | None = None) -> list[str]:
    knowledge = root / "knowledge"
    ids: list[str] = []
    with CanonWrite(knowledge, id_prefix="FIX", event=key) as write:
        for name in names:
            canon_id = write.allocate_for_type("Character")
            ids.append(canon_id)
            write.create_file(_char_path(root, canon_id, name.lower()), entity_yaml(canon_id, "Character", name))
        rel_id = write.allocate_for_type("Relationship")
        ids.append(rel_id)
        write.create_file(
            root / "knowledge" / "relationships" / f"{rel_id}-link" / "entity.yaml",
            relationship_yaml(rel_id, "LIVES_AT", ids[0], "FIX-LOC-000001"),
        )
        if companion is not None:
            write.write_companion(companion, '{"state": "committed", "ids": %s}\n' % ids)
    return ids


def test_every_row_of_a_multi_row_transaction_carries_the_label(basic_root: Path) -> None:
    key = f"promote-{uuid.uuid4()}"
    ids = _promote_batch(basic_root, key, ["Cy", "Di", "Ed"])
    rows = read_ledger(basic_root).reservations_for_event(key)
    assert sorted(r.canon_id for r in rows) == sorted(ids)
    assert len(rows) == 4
    report = validate(WorkingTreeSnapshot(basic_root))
    assert report.passed, [f.code for f in report.new_blocking]
    cli = subprocess.run(
        [sys.executable, "-m", "numeria_forge.cli", "integrity", "validate", "--repo", str(basic_root)],
        capture_output=True,
        text=True,
    )
    assert cli.returncode == 0, cli.stdout + cli.stderr


def test_a_later_transaction_with_the_same_label_is_refused_before_reserving(basic_root: Path) -> None:
    key = f"promote-{uuid.uuid4()}"
    first = _promote_batch(basic_root, key, ["Cy", "Di"])
    before = snapshot_bytes(basic_root)
    with pytest.raises(EventLabelAlreadyUsed) as raised:
        _promote_batch(basic_root, key, ["Zed"])
    assert raised.value.event == key
    assert raised.value.reserved_ids == sorted(first)
    assert isinstance(raised.value, CanonWriteRejected)
    assert snapshot_bytes(basic_root) == before  # nothing reserved, nothing written


def test_the_guard_also_refuses_a_reservation_only_transaction(basic_root: Path) -> None:
    key = "promote-reserve-only"
    with CanonWrite(basic_root / "knowledge", id_prefix="FIX", event=key) as write:
        write.allocate_for_type("Character")
    with pytest.raises(EventLabelAlreadyUsed):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX", event=key):
            pass


def test_an_edit_only_transaction_reserves_nothing_and_can_repeat_its_label(basic_root: Path) -> None:
    # Edits reserve no IDs, so the guard can't see them; their idempotency
    # comes from the base-hash precondition (spec §4.8), not the ledger.
    path = _char_path(basic_root, "FIX-CHR-000001", "ada")
    for name in ("Ada Two", "Ada Three"):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX", event="promote-edit") as write:
            write.update_file(path, entity_yaml("FIX-CHR-000001", "Character", name))
    assert read_ledger(basic_root).reservations_for_event("promote-edit") == []


def test_a_failed_transaction_with_a_label_can_be_followed_by_a_new_label(basic_root: Path) -> None:
    key = "promote-will-fail"
    before = snapshot_bytes(basic_root)
    with pytest.raises(CanonWriteRejected):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX", event=key) as write:
            write.allocate_for_type("Character")
            write.create_file(_char_path(basic_root, "FIX-CHR-000001", "dup"), entity_yaml("FIX-CHR-000001", "Character", "Dup"))
    assert snapshot_bytes(basic_root) == before
    # Rejected before the ledger append: the same label hasn't been used.
    _promote_batch(basic_root, key, ["Cy"])


@pytest.mark.parametrize(
    "label",
    ["", " ", "has space", "tab\there", "new\nline", "-leading-dash", ".dot", "x" * 129, "ünïcode", None],
)
def test_invalid_labels_are_refused(basic_root: Path, label) -> None:
    if label is None:
        CanonWrite(basic_root / "knowledge", event=None)  # None means "generate one"
        return
    with pytest.raises(ValueError):
        CanonWrite(basic_root / "knowledge", event=label)


@pytest.mark.parametrize("label", ["promote-3f2a", "a", "A.b_c-9", "x" * 128, f"promote-{uuid.uuid4()}"])
def test_valid_labels_are_accepted(basic_root: Path, label: str) -> None:
    assert CanonWrite(basic_root / "knowledge", event=label).event == label


def test_generated_labels_are_unchanged_and_unguarded(basic_root: Path) -> None:
    write = CanonWrite(basic_root / "knowledge")
    assert write.event.startswith("alloc-")
    assert write.event_supplied is False


# -- companion file ------------------------------------------------------


def test_companion_is_written_with_the_canon_change(basic_root: Path, tmp_path: Path) -> None:
    record = basic_root / "var" / "drafts" / "u" / "w" / "d1" / "promotion.json"
    ids = _promote_batch(basic_root, "promote-companion", ["Cy"], companion=record)
    assert record.is_file()
    assert ids[0] in record.read_text()


def test_companion_replaces_an_existing_file(basic_root: Path) -> None:
    record = basic_root / "var" / "drafts" / "promotion.json"
    record.parent.mkdir(parents=True)
    record.write_text('{"state": "started"}\n')
    _promote_batch(basic_root, "promote-replace", ["Cy"], companion=record)
    assert '"committed"' in record.read_text()


def test_companion_is_rolled_back_with_a_rejected_write(basic_root: Path) -> None:
    record = basic_root / "var" / "drafts" / "promotion.json"
    record.parent.mkdir(parents=True)
    record.write_text('{"state": "started"}\n')
    with pytest.raises(CanonWriteRejected):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX", event="promote-rejected") as write:
            write.create_file(_char_path(basic_root, "FIX-CHR-000001", "dup"), entity_yaml("FIX-CHR-000001", "Character", "Dup"))
            write.write_companion(record, '{"state": "committed"}\n')
    assert record.read_text() == '{"state": "started"}\n'


def test_companion_is_rolled_back_when_applying_fails(basic_root: Path, monkeypatch) -> None:
    import numeria_forge.integrity.writer as writer

    record = basic_root / "var" / "drafts" / "new" / "promotion.json"
    real_replace = writer.os.replace
    calls = {"n": 0}

    def failing_replace(src, dst):
        calls["n"] += 1
        if str(dst).endswith("promotion.json"):
            raise OSError("disk full (simulated)")
        return real_replace(src, dst)

    before = snapshot_bytes(basic_root)
    monkeypatch.setattr(writer.os, "replace", failing_replace)
    with pytest.raises(OSError):
        _promote_batch(basic_root, "promote-apply-fails", ["Cy"], companion=record)
    monkeypatch.setattr(writer.os, "replace", real_replace)
    assert not record.exists()
    after = snapshot_bytes(basic_root)
    # Canon files are restored; the ledger keeps the burned reservations.
    assert {k: v for k, v in after.items() if "ledger" not in k and "var/" not in k} == {
        k: v for k, v in before.items() if "ledger" not in k
    }


def test_companion_is_not_validated_as_canon(basic_root: Path) -> None:
    record = basic_root / "var" / "drafts" / "x.json"
    with CanonWrite(basic_root / "knowledge", id_prefix="FIX", event="promote-not-canon") as write:
        write.write_companion(record, "id: FIX-CHR-000001\ntype: Character\n")  # would be a duplicate if it were Canon
    assert record.is_file()


@pytest.mark.parametrize("where", ["knowledge/characters/x.json", "canon-integrity/x.json", "relative.json"])
def test_companion_must_be_outside_the_canon(basic_root: Path, where: str) -> None:
    path = Path(where) if where == "relative.json" else basic_root / where
    with pytest.raises(CanonWriteRejected):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.write_companion(path, "{}")


def test_only_one_companion_per_transaction(basic_root: Path) -> None:
    with pytest.raises(CanonWriteRejected):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.write_companion(basic_root / "var" / "a.json", "{}")
            write.write_companion(basic_root / "var" / "b.json", "{}")
