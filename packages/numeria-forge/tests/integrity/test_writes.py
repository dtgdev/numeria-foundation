from __future__ import annotations

import os
from pathlib import Path

import pytest

from numeria_forge.integrity import (
    AmbiguousCanonIdError,
    CanonIdNotFoundError,
    CanonWrite,
    CanonWriteRejected,
    assert_unambiguous,
    resolve_record_path,
)

from integrity_helpers import entity_yaml, relationship_yaml, snapshot_bytes, write_entity


def _rel_path(root: Path, canon_id: str, slug: str) -> Path:
    return root / "knowledge" / "relationships" / f"{canon_id}-{slug}" / "entity.yaml"


def test_multi_file_create_succeeds_and_reserves(basic_root: Path) -> None:
    knowledge = basic_root / "knowledge"
    with CanonWrite(knowledge, id_prefix="FIX") as write:
        char_id = write.allocate_for_type("Character")
        rel_id = write.allocate_for_type("Relationship")
        write.create_file(knowledge / "characters" / f"{char_id}-cy" / "entity.yaml", entity_yaml(char_id, "Character", "Cy"))
        write.create_file(_rel_path(basic_root, rel_id, "cy-lives"), relationship_yaml(rel_id, "LIVES_AT", char_id, "FIX-LOC-000001"))
    assert (knowledge / "characters" / f"{char_id}-cy" / "entity.yaml").is_file()
    assert _rel_path(basic_root, rel_id, "cy-lives").is_file()
    assert oct(_rel_path(basic_root, rel_id, "cy-lives").stat().st_mode & 0o777) == "0o644"


@pytest.mark.parametrize(
    ("rel_type", "source", "target", "code"),
    [
        # Same type, same casing, same endpoints: duplicate.
        ("LIVES_AT", "FIX-CHR-000001", "FIX-LOC-000001", "canon.duplicate-relationship"),
        # Type differs only by case: duplicate under Option A (and non-canonical casing).
        ("lives_at", "FIX-CHR-000001", "FIX-LOC-000001", "canon.duplicate-relationship"),
        # Endpoint differs only by case: no exact match, so a missing endpoint.
        ("LIVES_AT", "fix-chr-000001", "FIX-LOC-000001", "canon.relationship-endpoint-not-found"),
        ("LIVES_AT", "FIX-CHR-000001", "FIX-LOC-000099", "canon.relationship-endpoint-not-found"),
    ],
)
def test_rejected_relationship_leaves_canon_byte_for_byte_unchanged(
    basic_root: Path, rel_type: str, source: str, target: str, code: str
) -> None:
    before = snapshot_bytes(basic_root)
    with pytest.raises(CanonWriteRejected) as caught:
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            rel_id = write.allocate_for_type("Relationship")
            write.create_file(_rel_path(basic_root, rel_id, "dup"), relationship_yaml(rel_id, rel_type, source, target))
    assert code in {f.code for f in caught.value.findings}
    assert snapshot_bytes(basic_root) == before


def test_new_relationship_must_use_canonical_type_casing(basic_root: Path) -> None:
    with pytest.raises(CanonWriteRejected) as caught:
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            rel_id = write.allocate_for_type("Relationship")
            write.create_file(
                _rel_path(basic_root, rel_id, "friends"),
                relationship_yaml(rel_id, "fix_link", "FIX-CHR-000001", "FIX-CHR-000002"),
            )
    assert {f.code for f in caught.value.findings} == {"canon.non-canonical-relationship-type"}


def test_distinct_relationships_are_allowed(basic_root: Path) -> None:
    with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
        # Same endpoints, different type; and the swapped direction of FIX_LINK.
        a = write.allocate_for_type("Relationship")
        write.create_file(_rel_path(basic_root, a, "a"), relationship_yaml(a, "FIX_LINK", "FIX-CHR-000001", "FIX-CHR-000002"))
        b = write.allocate_for_type("Relationship")
        write.create_file(_rel_path(basic_root, b, "b"), relationship_yaml(b, "FIX_LINK", "FIX-CHR-000002", "FIX-CHR-000001"))


def test_draft_type_whitespace_is_still_a_duplicate(basic_root: Path) -> None:
    with pytest.raises(CanonWriteRejected) as caught:
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            rel_id = write.allocate_for_type("Relationship")
            write.create_file(
                _rel_path(basic_root, rel_id, "ws"),
                relationship_yaml(rel_id, "' LIVES_AT '", "FIX-CHR-000001", "FIX-LOC-000001"),
            )
    assert "canon.duplicate-relationship" in {f.code for f in caught.value.findings}


def test_ambiguous_endpoint_is_rejected(basic_root: Path) -> None:
    # A second file declaring FIX-CHR-000002 makes it ambiguous.
    write_entity(basic_root, "characters", "FIX-CHR-000002", "bo-copy", "type: Character\nname: Bo copy\n")
    before = snapshot_bytes(basic_root)
    with pytest.raises(CanonWriteRejected) as caught:
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            rel_id = write.allocate_for_type("Relationship")
            write.create_file(
                _rel_path(basic_root, rel_id, "amb"),
                relationship_yaml(rel_id, "LIVES_AT", "FIX-CHR-000002", "FIX-LOC-000001"),
            )
    assert "canon.relationship-endpoint-ambiguous" in {f.code for f in caught.value.findings}
    assert snapshot_bytes(basic_root) == before


def test_duplicate_entity_id_is_rejected(basic_root: Path) -> None:
    before = snapshot_bytes(basic_root)
    with pytest.raises(CanonWriteRejected):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.create_file(
                basic_root / "knowledge" / "characters" / "FIX-CHR-000001-again" / "entity.yaml",
                entity_yaml("FIX-CHR-000001", "Character", "Again"),
            )
    assert snapshot_bytes(basic_root) == before


def test_unreserved_id_is_rejected(basic_root: Path) -> None:
    with pytest.raises(CanonWriteRejected) as caught:
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.create_file(
                basic_root / "knowledge" / "characters" / "FIX-CHR-000030-x" / "entity.yaml",
                entity_yaml("FIX-CHR-000030", "Character", "X"),
            )
    assert "ledger.unreserved-id" in {f.code for f in caught.value.findings}


def test_failure_mid_write_rolls_back_every_file(basic_root: Path, monkeypatch) -> None:
    knowledge = basic_root / "knowledge"
    edited = knowledge / "characters" / "FIX-CHR-000002-bo" / "entity.yaml"
    before = snapshot_bytes(basic_root)
    real_replace = os.replace
    calls = {"n": 0}

    def flaky_replace(src, dst, *args, **kwargs):
        if str(dst).endswith("entity.yaml"):
            calls["n"] += 1
            if calls["n"] == 3:
                raise OSError("disk full (simulated)")
        return real_replace(src, dst, *args, **kwargs)

    monkeypatch.setattr(os, "replace", flaky_replace)
    with pytest.raises(OSError, match="simulated"):
        with CanonWrite(knowledge, id_prefix="FIX") as write:
            a = write.allocate_for_type("Character")
            write.create_file(knowledge / "characters" / f"{a}-a" / "entity.yaml", entity_yaml(a, "Character", "A"))
            write.update_file(edited, edited.read_text() + "note: edited\n")
            r = write.allocate_for_type("Relationship")
            write.create_file(_rel_path(basic_root, r, "a"), relationship_yaml(r, "LIVES_AT", a, "FIX-LOC-000001"))
    after = snapshot_bytes(basic_root)
    ledger_key = "canon-integrity/ledger.tsv"
    # Reservations stay (an allocated ID is never reused); every Canon file is restored.
    assert {k: v for k, v in after.items() if k != ledger_key} == {
        k: v for k, v in before.items() if k != ledger_key
    }
    assert not any(".canon-" in k or ".trash-" in k for k in after)


def test_exception_inside_block_writes_nothing(basic_root: Path) -> None:
    before = snapshot_bytes(basic_root)
    with pytest.raises(RuntimeError):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            a = write.allocate_for_type("Character")
            write.create_file(basic_root / "knowledge" / "characters" / f"{a}-a" / "entity.yaml", entity_yaml(a, "Character", "A"))
            raise RuntimeError("caller changed its mind")
    assert snapshot_bytes(basic_root) == before


def test_create_refuses_to_overwrite(basic_root: Path) -> None:
    existing = basic_root / "knowledge" / "characters" / "FIX-CHR-000001-ada" / "entity.yaml"
    with pytest.raises(CanonWriteRejected, match="already exists"):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.create_file(existing, "id: FIX-CHR-000001\n")


def test_update_detects_concurrent_change(basic_root: Path) -> None:
    path = basic_root / "knowledge" / "characters" / "FIX-CHR-000001-ada" / "entity.yaml"
    stale = path.read_bytes()
    path.write_text(path.read_text() + "changed: true\n")
    with pytest.raises(CanonWriteRejected, match="changed since it was read"):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.update_file(path, "id: FIX-CHR-000001\ntype: Character\n", expected=stale)


def test_resolver_refuses_ambiguous_and_missing_ids(basic_root: Path) -> None:
    knowledge = basic_root / "knowledge"
    assert resolve_record_path(knowledge, "FIX-CHR-000001").parent.name == "FIX-CHR-000001-ada"
    with pytest.raises(CanonIdNotFoundError):
        resolve_record_path(knowledge, "FIX-CHR-000099")
    copy = write_entity(basic_root, "characters", "FIX-CHR-000001", "ada-copy", "type: Character\n")
    with pytest.raises(AmbiguousCanonIdError) as caught:
        resolve_record_path(knowledge, "FIX-CHR-000001")
    assert len(caught.value.paths) == 2
    with pytest.raises(AmbiguousCanonIdError):
        assert_unambiguous(knowledge, "FIX-CHR-000001", copy)


def test_remove_tree_is_all_or_nothing(basic_root: Path) -> None:
    knowledge = basic_root / "knowledge"
    folder = knowledge / "relationships" / "FIX-REL-000001-ada-lives-at-hill"
    with CanonWrite(knowledge, id_prefix="FIX") as write:
        write.remove_tree(folder)
    assert not folder.exists()
    assert not any(p.name.startswith(".trash-") for p in (basic_root / "canon-integrity").iterdir())
