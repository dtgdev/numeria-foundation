"""A2 (Canon Write Access Hardening): inside an HTTP request, CanonWrite
refuses to start unless the backend's Canon write guard authorized the
request. Outside a request (CLI, worker, recovery) nothing changes.
Synthetic FIX- roots only."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from numeria_forge.integrity import (
    CanonWrite,
    CanonWriteUnguarded,
    current_request_gate,
    open_canon_write,
    request_gate,
    update_record_file,
)

from integrity_helpers import entity_yaml, snapshot_bytes


def _create(knowledge: Path) -> str:
    with CanonWrite(knowledge, id_prefix="FIX") as write:
        char_id = write.allocate_for_type("Character")
        write.create_file(knowledge / "characters" / f"{char_id}-gate" / "entity.yaml", entity_yaml(char_id, "Character", "Gate"))
    return char_id


def test_outside_a_request_writes_are_unaffected(basic_root: Path) -> None:
    assert current_request_gate() is None
    assert _create(basic_root / "knowledge")


def test_an_unauthorized_request_writes_nothing(basic_root: Path) -> None:
    knowledge = basic_root / "knowledge"
    record = knowledge / "characters" / "FIX-CHR-000001-ada" / "entity.yaml"
    before = snapshot_bytes(basic_root)
    with request_gate():
        with pytest.raises(CanonWriteUnguarded):
            _create(knowledge)
        with pytest.raises(CanonWriteUnguarded):
            with open_canon_write(knowledge):
                pass
        with pytest.raises(CanonWriteUnguarded):
            update_record_file(record, record.read_text() + "note: x\n", canon_id="FIX-CHR-000001", knowledge_root=knowledge)
    assert snapshot_bytes(basic_root) == before


def test_an_authorized_request_writes(basic_root: Path) -> None:
    with request_gate() as gate:
        gate.authorize(capability="canon.write", actor="FIX-USR-000001")
        assert _create(basic_root / "knowledge")


def test_the_gate_is_shared_with_worker_threads(basic_root: Path) -> None:
    """FastAPI runs sync dependencies and endpoints in worker threads with
    a copy of the context: authorizing in one must be seen by the other."""

    import contextvars

    results: list = []
    with request_gate() as gate:
        context = contextvars.copy_context()

        def authorize():
            current_request_gate().authorize(capability="canon.write", actor="FIX-USR-000001")

        thread = threading.Thread(target=context.run, args=(authorize,))
        thread.start()
        thread.join()
        assert gate.authorized
        results.append(_create(basic_root / "knowledge"))
    assert results and current_request_gate() is None
