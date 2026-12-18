"""D9 (Studio Draft Lane §4.7): write-ahead journal and crash recovery.

A child process runs one multi-file ``CanonWrite`` on a synthetic FIX-
root and is killed with SIGKILL at a named point (the crash hook is
honoured only for roots under the OS temp folder). The test then checks
what is on disk, runs recovery, and checks the result.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from numeria_forge.integrity import CanonWrite, EventLabelAlreadyUsed, IncompleteWriteError, recover_incomplete_writes
from numeria_forge.integrity.journal import CRASH_ENV, journal_directory, journal_files
from numeria_forge.integrity.ledger import read_ledger
from numeria_forge.integrity.snapshot import WorkingTreeSnapshot
from numeria_forge.integrity.validator import INCOMPLETE_WRITE, validate

from integrity_helpers import entity_yaml, snapshot_bytes

HELPERS = str(Path(__file__).parent)

STARTED = '{"key": "K", "state": "started"}\n'
COMMITTED = '{"key": "K", "state": "committed"}\n'
FAILED = '{"key": "K", "state": "failed"}\n'

# Kinds: "batch" = 4 creates (characters + relationship) + 1 update + 1
# folder removal + companion; "edit" = 2 updates + companion.
CHILD = textwrap.dedent(
    """
    import sys
    from pathlib import Path
    sys.path.insert(0, {helpers!r})
    from integrity_helpers import entity_yaml, relationship_yaml
    from numeria_forge.integrity import CanonWrite

    root = Path(sys.argv[1]); kind = sys.argv[2]; key = sys.argv[3]
    knowledge = root / "knowledge"
    companion = root / "var" / "drafts" / "promotion.json"
    with CanonWrite(knowledge, id_prefix="FIX", event=key) as write:
        if kind == "batch":
            ids = [write.allocate_for_type("Character") for _ in range(3)]
            for n, cid in enumerate(ids):
                write.create_file(knowledge / "characters" / f"{{cid}}-new{{n}}" / "entity.yaml", entity_yaml(cid, "Character", f"New {{n}}"))
            rel = write.allocate_for_type("Relationship")
            write.create_file(knowledge / "relationships" / f"{{rel}}-new" / "entity.yaml", relationship_yaml(rel, "LIVES_AT", ids[0], "FIX-LOC-000001"))
            write.update_file(knowledge / "characters" / "FIX-CHR-000001-ada" / "entity.yaml", entity_yaml("FIX-CHR-000001", "Character", "Ada EDITED"))
            write.remove_tree(knowledge / "scenes" / "FIX-SCN-000002-spare")
        else:
            write.update_file(knowledge / "characters" / "FIX-CHR-000001-ada" / "entity.yaml", entity_yaml("FIX-CHR-000001", "Character", "Ada EDITED"))
            write.update_file(knowledge / "characters" / "FIX-CHR-000002-bo" / "entity.yaml", entity_yaml("FIX-CHR-000002", "Character", "Bo EDITED"))
        write.write_companion(companion, {committed!r}, on_rollback={failed!r})
    print("completed")
    """
).format(helpers=HELPERS, committed=COMMITTED, failed=FAILED)

RECOVER_CHILD = textwrap.dedent(
    """
    import sys
    from pathlib import Path
    from numeria_forge.integrity import recover_incomplete_writes
    print(recover_incomplete_writes(Path(sys.argv[1]) / "knowledge"))
    """
)

BEFORE_COMPLETE = ["prepared", "journal-pending", "ledger-appended", "applied-1", "applied-mid", "applied-last"]
AFTER_COMPLETE = ["complete-renamed", "complete-marked", "cleanup-started", "cleanup-mid", "journal-removed"]


@pytest.fixture
def crash_root(basic_root: Path) -> Path:
    from integrity_helpers import write_entity

    write_entity(basic_root, "scenes", "FIX-SCN-000002", "spare", "type: Scene\ntitle: Spare\n")
    (basic_root / "knowledge" / "scenes" / "FIX-SCN-000002-spare" / "notes.yaml").write_text("note: keep me\n")
    ledger = (basic_root / "canon-integrity" / "ledger.tsv").read_text()
    lines = ledger.splitlines()
    lines.append("FIX-SCN\tFIX-SCN-000002\tseed-test")
    header = [line for line in lines if line.startswith("#")]
    rows = sorted(
        (line for line in lines if not line.startswith("#")),
        key=lambda line: (line.split("\t")[0], int(line.split("\t")[1].rsplit("-", 1)[1]), line.split("\t")[2]),
    )
    (basic_root / "canon-integrity" / "ledger.tsv").write_text("\n".join(header + rows) + "\n")
    companion = basic_root / "var" / "drafts" / "promotion.json"
    companion.parent.mkdir(parents=True)
    companion.write_text(STARTED)
    assert validate(WorkingTreeSnapshot(basic_root)).passed
    return basic_root


def _run(script: str, *args: str, crash_at: str | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop(CRASH_ENV, None)
    if crash_at:
        env[CRASH_ENV] = crash_at
    child = Path(args[0]).parent / f"child-{abs(hash(script))}.py"
    child.write_text(script)
    try:
        return subprocess.run([sys.executable, str(child), *args], capture_output=True, text=True, env=env, timeout=60)
    finally:
        child.unlink(missing_ok=True)


def _canon(root: Path) -> dict[str, bytes]:
    return {k: v for k, v in snapshot_bytes(root).items() if k.startswith("knowledge/")}


def _key_rows(root: Path, key: str) -> list[str]:
    return [r.canon_id for r in read_ledger(root).reservations_for_event(key)]


def _companion(root: Path) -> str:
    return (root / "var" / "drafts" / "promotion.json").read_text()


@pytest.mark.parametrize("kind", ["batch", "edit"])
@pytest.mark.parametrize("point", BEFORE_COMPLETE)
def test_killed_before_the_complete_marker_rolls_back(crash_root: Path, kind: str, point: str) -> None:
    key = f"promote-{kind}-{point}"
    canon_before = _canon(crash_root)
    result = _run(CHILD, str(crash_root), kind, key, crash_at=point)
    assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr

    journal_written = point != "prepared"
    report = validate(WorkingTreeSnapshot(crash_root))
    assert (INCOMPLETE_WRITE in {f.code for f in report.new_blocking}) == journal_written

    recover_incomplete_writes(crash_root / "knowledge")

    assert _canon(crash_root) == canon_before  # byte-identical Canon
    assert not journal_files(crash_root)
    assert not any(journal_directory(crash_root).iterdir())
    # The companion (promotion record) is "failed" once the journal existed,
    # untouched ("started" -> resolves as not started) before that.
    assert _companion(crash_root) == (FAILED if journal_written else STARTED)
    rows = _key_rows(crash_root, key)
    if kind == "batch" and point not in ("prepared", "journal-pending"):
        assert len(rows) == 4  # burned IDs stay reserved
    else:
        assert rows == []
    assert validate(WorkingTreeSnapshot(crash_root)).passed

    # A retry with a new key succeeds after a rollback.
    retry = _run(CHILD, str(crash_root), kind, key + "-retry")
    assert retry.returncode == 0, retry.stdout + retry.stderr
    assert _companion(crash_root) == COMMITTED
    assert validate(WorkingTreeSnapshot(crash_root)).passed


@pytest.mark.parametrize("kind", ["batch", "edit"])
@pytest.mark.parametrize("point", AFTER_COMPLETE)
def test_killed_after_the_complete_marker_is_committed(crash_root: Path, kind: str, point: str) -> None:
    key = f"promote-{kind}-{point}"
    result = _run(CHILD, str(crash_root), kind, key, crash_at=point)
    assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr

    has_journal = point != "journal-removed"
    report = validate(WorkingTreeSnapshot(crash_root))
    assert (INCOMPLETE_WRITE in {f.code for f in report.new_blocking}) == has_journal

    # Recovery runs at the start of the next CanonWrite, too.
    with CanonWrite(crash_root / "knowledge", id_prefix="FIX") as write:
        pass
    assert not journal_files(crash_root)
    assert not any(journal_directory(crash_root).iterdir())
    assert _companion(crash_root) == COMMITTED
    ada = (crash_root / "knowledge" / "characters" / "FIX-CHR-000001-ada" / "entity.yaml").read_text()
    assert "Ada EDITED" in ada
    if kind == "batch":
        assert len(_key_rows(crash_root, key)) == 4
        assert not (crash_root / "knowledge" / "scenes" / "FIX-SCN-000002-spare").exists()
        assert len(list((crash_root / "knowledge" / "characters").glob("*-new*/entity.yaml"))) == 3
    assert validate(WorkingTreeSnapshot(crash_root)).passed

    # A retry with the same key after a commit is refused by the D8 guard
    # (creates); the promotion layer returns the stored result instead.
    if kind == "batch":
        with pytest.raises(EventLabelAlreadyUsed):
            with CanonWrite(crash_root / "knowledge", id_prefix="FIX", event=key):
                pass


def test_interrupted_recovery_reaches_the_same_end_state(crash_root: Path) -> None:
    canon_before = _canon(crash_root)
    assert _run(CHILD, str(crash_root), "batch", "promote-int", crash_at="applied-last").returncode == -signal.SIGKILL
    # Kill recovery itself after its first step, twice, then let it finish.
    for _ in range(2):
        killed = _run(RECOVER_CHILD, str(crash_root), crash_at="recovery-step")
        assert killed.returncode == -signal.SIGKILL, killed.stdout + killed.stderr
    finished = _run(RECOVER_CHILD, str(crash_root))
    assert finished.returncode == 0, finished.stderr
    assert _canon(crash_root) == canon_before
    assert _companion(crash_root) == FAILED
    assert validate(WorkingTreeSnapshot(crash_root)).passed


@pytest.mark.parametrize("damage", ["corrupt", "delete"])
def test_a_damaged_pre_image_blocks_writers_and_is_never_guessed(crash_root: Path, damage: str) -> None:
    assert _run(CHILD, str(crash_root), "edit", "promote-dmg", crash_at="applied-last").returncode == -signal.SIGKILL
    [journal_path] = journal_files(crash_root)
    folder = journal_path.with_suffix("")
    pre = sorted((folder / "pre").iterdir())[0]
    if damage == "corrupt":
        pre.write_bytes(b"tampered\n")
    else:
        pre.unlink()
    edited = snapshot_bytes(crash_root)

    with pytest.raises(IncompleteWriteError):
        recover_incomplete_writes(crash_root / "knowledge")
    with pytest.raises(IncompleteWriteError):
        with CanonWrite(crash_root / "knowledge", id_prefix="FIX"):
            pass
    report = validate(WorkingTreeSnapshot(crash_root))
    assert INCOMPLETE_WRITE in {f.code for f in report.new_blocking}
    assert journal_path.exists()
    # Nothing was guessed: the Canon files weren't touched by the failed recovery.
    assert {k: v for k, v in snapshot_bytes(crash_root).items() if k.startswith("knowledge/")} == {
        k: v for k, v in edited.items() if k.startswith("knowledge/")
    }


def test_an_unreadable_journal_blocks_writers(crash_root: Path) -> None:
    directory = journal_directory(crash_root)
    directory.mkdir(parents=True)
    (directory / "txn-bad.json").write_text("{not json")
    with pytest.raises(IncompleteWriteError):
        with CanonWrite(crash_root / "knowledge", id_prefix="FIX"):
            pass


def test_the_forge_cli_recovers_and_validate_reports_until_then(crash_root: Path) -> None:
    assert _run(CHILD, str(crash_root), "batch", "promote-cli", crash_at="applied-mid").returncode == -signal.SIGKILL
    validate_cli = [sys.executable, "-m", "numeria_forge.cli", "integrity", "validate", "--repo", str(crash_root)]
    failing = subprocess.run(validate_cli, capture_output=True, text=True)
    assert failing.returncode == 1 and INCOMPLETE_WRITE in failing.stdout
    recovered = subprocess.run(
        [sys.executable, "-m", "numeria_forge.cli", "integrity", "recover", "--repo", str(crash_root)],
        capture_output=True,
        text=True,
    )
    assert recovered.returncode == 0, recovered.stdout + recovered.stderr
    assert "rolled back" in recovered.stdout
    assert subprocess.run(validate_cli, capture_output=True, text=True).returncode == 0


def test_an_exception_during_apply_rolls_back_through_the_journal(crash_root: Path, monkeypatch) -> None:
    import numeria_forge.integrity.writer as writer

    canon_before = _canon(crash_root)
    real_replace = writer.os.replace
    calls = {"n": 0}

    def flaky_replace(src, dst):
        calls["n"] += 1
        if calls["n"] == 4:
            raise OSError("disk full (simulated)")
        return real_replace(src, dst)

    monkeypatch.setattr(writer.os, "replace", flaky_replace)
    with pytest.raises(OSError):
        with CanonWrite(crash_root / "knowledge", id_prefix="FIX", event="promote-exc") as write:
            for n in range(3):
                cid = write.allocate_for_type("Character")
                write.create_file(crash_root / "knowledge" / "characters" / f"{cid}-x{n}" / "entity.yaml", entity_yaml(cid, "Character", f"X{n}"))
            write.update_file(
                crash_root / "knowledge" / "characters" / "FIX-CHR-000001-ada" / "entity.yaml",
                entity_yaml("FIX-CHR-000001", "Character", "Ada EDITED"),
            )
            write.write_companion(crash_root / "var" / "drafts" / "promotion.json", COMMITTED, on_rollback=FAILED)
    monkeypatch.setattr(writer.os, "replace", real_replace)
    assert _canon(crash_root) == canon_before
    assert _companion(crash_root) == FAILED
    assert not journal_files(crash_root)
    assert len(_key_rows(crash_root, "promote-exc")) == 3


def test_journal_records_paths_and_hashes_not_content(crash_root: Path) -> None:
    assert _run(CHILD, str(crash_root), "edit", "promote-privacy", crash_at="applied-1").returncode == -signal.SIGKILL
    [journal_path] = journal_files(crash_root)
    text = journal_path.read_text()
    assert "Ada EDITED" not in text and "committed" not in text
    data = json.loads(text)
    assert data["status"] == "pending" and data["event"] == "promote-privacy"
    recover_incomplete_writes(crash_root / "knowledge")


def test_the_crash_hook_is_ignored_outside_the_temp_folder(monkeypatch, tmp_path: Path) -> None:
    from numeria_forge.integrity.journal import crash_point

    monkeypatch.setenv(CRASH_ENV, "prepared")
    crash_point(Path("/srv/not-temporary"), "prepared")  # must return, not kill


# -- review fixes (2026-12-17 22:06) ------------------------------------------


def _batch_in_process(root: Path, key: str) -> None:
    from integrity_helpers import relationship_yaml

    knowledge = root / "knowledge"
    with CanonWrite(knowledge, id_prefix="FIX", event=key) as write:
        ids = [write.allocate_for_type("Character") for _ in range(2)]
        for n, cid in enumerate(ids):
            write.create_file(knowledge / "characters" / f"{cid}-new{n}" / "entity.yaml", entity_yaml(cid, "Character", f"New {n}"))
        write.update_file(
            knowledge / "characters" / "FIX-CHR-000001-ada" / "entity.yaml",
            entity_yaml("FIX-CHR-000001", "Character", "Ada EDITED"),
        )
        write.write_companion(root / "var" / "drafts" / "promotion.json", COMMITTED, on_rollback=FAILED)


def _fail_marker_flush(monkeypatch) -> None:
    """The complete marker's rename succeeds; flushing its folder then fails."""

    import numeria_forge.integrity.journal as journal_module

    real = journal_module.fsync_dir
    state = {"failed": False}

    def flaky(path):
        if not state["failed"] and any('"complete"' in p.read_text() for p in Path(path).glob("txn-*.json")):
            state["failed"] = True
            raise OSError(5, "Input/output error (simulated)")
        return real(path)

    monkeypatch.setattr(journal_module, "fsync_dir", flaky)


def test_a_failed_flush_after_the_complete_marker_never_rolls_back(crash_root: Path, monkeypatch) -> None:
    from numeria_forge.integrity import CommitOutcomeUnknown

    _fail_marker_flush(monkeypatch)
    with pytest.raises(CommitOutcomeUnknown):
        _batch_in_process(crash_root, "promote-marker-flush")
    monkeypatch.undo()
    # Nothing was rolled back or cleaned up: the journal says complete, pre-images remain.
    [journal_path] = journal_files(crash_root)
    assert json.loads(journal_path.read_text())["status"] == "complete"
    assert any((journal_path.with_suffix("") / "pre").iterdir())
    assert "Ada EDITED" in (crash_root / "knowledge" / "characters" / "FIX-CHR-000001-ada" / "entity.yaml").read_text()
    assert INCOMPLETE_WRITE in {f.code for f in validate(WorkingTreeSnapshot(crash_root)).new_blocking}
    # Recovery finishes it forward: committed, consistent.
    recover_incomplete_writes(crash_root / "knowledge")
    assert _companion(crash_root) == COMMITTED
    assert len(list((crash_root / "knowledge" / "characters").glob("*-new*/entity.yaml"))) == 2
    assert len(_key_rows(crash_root, "promote-marker-flush")) == 2
    assert validate(WorkingTreeSnapshot(crash_root)).passed


def test_if_a_power_loss_undoes_the_unflushed_marker_recovery_rolls_back_in_full(crash_root: Path, monkeypatch) -> None:
    from numeria_forge.integrity import CommitOutcomeUnknown

    canon_before = _canon(crash_root)
    _fail_marker_flush(monkeypatch)
    with pytest.raises(CommitOutcomeUnknown):
        _batch_in_process(crash_root, "promote-marker-lost")
    monkeypatch.undo()
    # Simulate the rename not surviving: the journal is back to pending.
    [journal_path] = journal_files(crash_root)
    data = json.loads(journal_path.read_text())
    data["status"] = "pending"
    journal_path.write_text(json.dumps(data))
    recover_incomplete_writes(crash_root / "knowledge")
    assert _canon(crash_root) == canon_before
    assert _companion(crash_root) == FAILED
    assert validate(WorkingTreeSnapshot(crash_root)).passed


def test_writers_wait_for_recovery_after_an_unconfirmed_commit(crash_root: Path, monkeypatch) -> None:
    from numeria_forge.integrity import CommitOutcomeUnknown

    _fail_marker_flush(monkeypatch)
    with pytest.raises(CommitOutcomeUnknown):
        _batch_in_process(crash_root, "promote-marker-next")
    monkeypatch.undo()
    # The next CanonWrite recovers first (finishing the commit), then proceeds.
    with CanonWrite(crash_root / "knowledge", id_prefix="FIX") as write:
        assert any("finished" in action for action in write.recovered)
    assert not journal_files(crash_root)


def test_a_failed_full_flush_on_macos_fails_closed(crash_root: Path, monkeypatch) -> None:
    import numeria_forge.integrity.durable as durable

    canon_before = snapshot_bytes(crash_root)

    def refuse(fd, command, *args):
        raise OSError(45, "Operation not supported")

    monkeypatch.setattr(durable, "_FULLFSYNC", 51)  # macOS's F_FULLFSYNC
    monkeypatch.setattr(durable.fcntl, "fcntl", refuse)
    with pytest.raises(durable.DurabilityError):
        durable.full_fsync(0)
    with pytest.raises(durable.DurabilityError):
        _batch_in_process(crash_root, "promote-no-fullfsync")
    monkeypatch.undo()
    # Refused while preparing: nothing reserved, nothing written, no journal left.
    assert snapshot_bytes(crash_root) == canon_before
    assert not journal_files(crash_root)
    assert validate(WorkingTreeSnapshot(crash_root)).passed
