from __future__ import annotations

import multiprocessing
from pathlib import Path

import pytest

from numeria_forge.integrity import CanonWrite, CanonWriteRejected, LedgerError
from numeria_forge.integrity.ledger import parse_ledger, read_ledger
from numeria_forge.integrity import writer as writer_module

from integrity_helpers import entity_yaml, snapshot_bytes, write_entity


def test_ledger_round_trip_keeps_header_and_sorts() -> None:
    text = "# header\nFIX-CHR\tFIX-CHR-000002\tseed\nFIX-CHR\tFIX-CHR-000010\tseed\n"
    ledger = parse_ledger(text)
    assert ledger.problems == []
    assert ledger.high_water_mark("FIX-CHR") == 10
    assert ledger.render() == text


def test_ledger_reports_unsorted_malformed_and_duplicate_lines() -> None:
    ledger = parse_ledger(
        "FIX-CHR\tFIX-CHR-000003\ta\n"
        "FIX-CHR\tFIX-CHR-000001\tb\n"
        "FIX-CHR\tFIX-LOC-000001\tc\n"
        "FIX-CHR\tFIX-CHR-000003\td\n"
    )
    messages = {p.message for p in ledger.problems}
    assert "Reservation lines are not sorted." in messages
    assert "Malformed reservation line." in messages
    assert set(ledger.duplicate_reservations()) == {"FIX-CHR-000003"}


def test_allocation_uses_ledger_high_water_mark_not_files(basic_root: Path) -> None:
    # A deleted record: FIX-CHR-000007 was reserved but its file no longer exists.
    ledger_file = basic_root / "canon-integrity" / "ledger.tsv"
    lines = ledger_file.read_text().splitlines()
    lines.append("FIX-CHR\tFIX-CHR-000007\tseed-test")
    ledger_file.write_text("\n".join([lines[0]] + sorted(lines[1:])) + "\n")

    with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
        new_id = write.allocate_for_type("Character")
        write.create_file(
            basic_root / "knowledge" / "characters" / f"{new_id}-cy" / "entity.yaml",
            entity_yaml(new_id, "Character", "Cy"),
        )
    assert new_id == "FIX-CHR-000008"
    assert read_ledger(basic_root).is_reserved("FIX-CHR-000008")


def test_allocation_skips_ids_present_only_on_disk(basic_root: Path) -> None:
    # An untracked record whose ID was never reserved must not be handed out again.
    write_entity(basic_root, "characters", "FIX-CHR-000005", "untracked", "type: Character\nname: U\n")
    with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
        assert write.allocate_for_type("Character") == "FIX-CHR-000006"
        assert write.allocate_for_type("Character") == "FIX-CHR-000007"
        # Nothing staged for one of them: allocation alone still reserves.


def test_explicit_id_must_be_free_and_in_namespace(basic_root: Path) -> None:
    knowledge = basic_root / "knowledge"
    with pytest.raises(CanonWriteRejected, match="already declared"):
        with CanonWrite(knowledge, id_prefix="FIX") as write:
            write.reserve_explicit("FIX-CHR-000001", "Character")
    with pytest.raises(CanonWriteRejected, match="Character IDs use FIX-CHR"):
        with CanonWrite(knowledge, id_prefix="FIX") as write:
            write.reserve_explicit("FIX-LOC-000009", "Character")
    with pytest.raises(CanonWriteRejected, match="not a Canon ID"):
        with CanonWrite(knowledge, id_prefix="FIX") as write:
            write.reserve_explicit("chr-1", "Character")
    with CanonWrite(knowledge, id_prefix="FIX") as write:
        chosen = write.reserve_explicit("FIX-CHR-000040", "Character")
        write.create_file(
            knowledge / "characters" / f"{chosen}-forty" / "entity.yaml",
            entity_yaml(chosen, "Character", "Forty"),
        )
    with pytest.raises(CanonWriteRejected, match="already"):
        with CanonWrite(knowledge, id_prefix="FIX") as write:
            write.reserve_explicit("FIX-CHR-000040", "Character")


def test_missing_ledger_on_a_non_temporary_root_refuses(basic_root: Path, monkeypatch) -> None:
    # Supply a complete synthetic access setup so this test reaches the
    # missing-ledger guard rather than the new earlier access-setup guard.
    (basic_root / "numeria.yaml").write_text(
        "knowledge_root: knowledge\ncanon:\n  governing_workspace: FIX-WS-000001\n",
        encoding="utf-8",
    )
    write_entity(
        basic_root, "workspaces", "FIX-WS-000001", "workspace",
        "type: Workspace\nname: Fixture\n",
    )
    write_entity(
        basic_root, "users", "FIX-USR-000001", "owner",
        "type: User\naccount_status: active\nname: Fixture owner\n",
    )
    write_entity(
        basic_root, "memberships", "FIX-MEM-000001", "owner",
        "type: WorkspaceMembership\nuser: FIX-USR-000001\nworkspace: FIX-WS-000001\n"
        "role: owner\nmembership_status: active\n",
    )
    (basic_root / "canon-integrity" / "ledger.tsv").unlink()
    monkeypatch.setattr(writer_module, "_is_temporary_root", lambda path: False)
    before = snapshot_bytes(basic_root)
    with pytest.raises(LedgerError, match="No reservation ledger"):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX"):
            pass
    assert snapshot_bytes(basic_root) == before


def test_temporary_root_without_ledger_is_auto_seeded(make_root) -> None:
    root = make_root("noledger")
    write_entity(root, "characters", "FIX-CHR-000003", "c", "type: Character\nname: C\n")
    with CanonWrite(root / "knowledge", id_prefix="FIX") as write:
        assert write.allocate_for_type("Character") == "FIX-CHR-000004"
    assert read_ledger(root).is_reserved("FIX-CHR-000003")


def _allocate_one(args: tuple[str, int]) -> str:
    knowledge, index = args
    with CanonWrite(Path(knowledge), id_prefix="FIX") as write:
        new_id = write.allocate_for_type("Character")
        write.create_file(
            Path(knowledge) / "characters" / f"{new_id}-p{index}" / "entity.yaml",
            entity_yaml(new_id, "Character", f"P{index}"),
        )
    return new_id


def test_concurrent_processes_never_get_the_same_id(basic_root: Path) -> None:
    knowledge = str(basic_root / "knowledge")
    with multiprocessing.get_context("spawn").Pool(4) as pool:
        ids = pool.map(_allocate_one, [(knowledge, i) for i in range(8)])
    assert len(set(ids)) == 8
    ledger = read_ledger(basic_root)
    assert ledger.duplicate_reservations() == {}
    assert all(ledger.is_reserved(i) for i in ids)
