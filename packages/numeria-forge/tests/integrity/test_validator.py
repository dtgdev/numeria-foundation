from __future__ import annotations

import subprocess
from pathlib import Path

from typer.testing import CliRunner

from numeria_forge.cli import app
from numeria_forge.integrity.baseline import BaselineEntry, render_baseline
from numeria_forge.integrity.snapshot import GitIndexSnapshot, WorkingTreeSnapshot
from numeria_forge.integrity.validator import validate

from integrity_helpers import relationship_yaml, write_entity


def _codes(root: Path) -> set[str]:
    return {f.code for f in validate(WorkingTreeSnapshot(root)).new_blocking}


def test_clean_root_passes(basic_root: Path) -> None:
    report = validate(WorkingTreeSnapshot(basic_root))
    assert report.passed, [f.to_dict() for f in report.findings]
    assert report.record_count == 7
    assert report.relationship_count == 2


def test_direct_yaml_edits_are_detected(basic_root: Path) -> None:
    # An agent writes YAML by hand: duplicate ID, unreserved ID, bad folder name.
    write_entity(basic_root, "characters", "FIX-CHR-000001", "copy", "type: Character\n")
    write_entity(basic_root, "characters", "FIX-CHR-000050", "new", "type: Character\n")
    misnamed = basic_root / "knowledge" / "characters" / "FIX-CHR-000060-x" / "entity.yaml"
    misnamed.parent.mkdir()
    misnamed.write_text("id: FIX-CHR-000061\ntype: Character\n")
    codes = _codes(basic_root)
    assert {"canon.duplicate-id", "ledger.unreserved-id", "canon.id-path-mismatch"} <= codes


def test_relationship_identity_cases(basic_root: Path) -> None:
    rels = basic_root / "knowledge" / "relationships"

    def add(canon_id: str, rel_type: str, source: str, target: str) -> None:
        path = rels / f"{canon_id}-x" / "entity.yaml"
        path.parent.mkdir()
        path.write_text(relationship_yaml(canon_id, rel_type, source, target))

    add("FIX-REL-000010", "lives_at", "FIX-CHR-000001", "FIX-LOC-000001")  # case-only duplicate
    add("FIX-REL-000011", "FIX_LINK", "FIX-CHR-000001", "FIX-CHR-000002")
    add("FIX-REL-000012", "FIX_LINK", "FIX-CHR-000002", "FIX-CHR-000001")  # swapped: distinct
    add("FIX-REL-000013", "LIVES_AT", "FIX-CHR-000002", "FIX-LOC-000001")  # different source: distinct
    report = validate(WorkingTreeSnapshot(basic_root))
    duplicates = [f for f in report.findings if f.code == "canon.duplicate-relationship"]
    assert [d.canon_id for d in duplicates] == ["FIX-REL-000001,FIX-REL-000010"]
    assert {f.canon_id for f in report.findings if f.code == "canon.non-canonical-relationship-type"} == {
        "FIX-REL-000010"
    }


def test_duplicate_reservation_is_detected_even_after_a_clean_merge(basic_root: Path) -> None:
    ledger = basic_root / "canon-integrity" / "ledger.tsv"
    lines = ledger.read_text().splitlines()
    lines.append("FIX-CHR\tFIX-CHR-000002\tbranch-b")
    ledger.write_text("\n".join([lines[0]] + sorted(lines[1:])) + "\n")
    assert "ledger.duplicate-reservation" in _codes(basic_root)


def test_baseline_exempts_only_the_exact_finding(basic_root: Path) -> None:
    copy = write_entity(basic_root, "characters", "FIX-CHR-000002", "bo-copy", "type: Character\nname: Copy\n")
    report = validate(WorkingTreeSnapshot(basic_root))
    duplicate = next(f for f in report.new_blocking if f.code == "canon.duplicate-id")
    baseline = basic_root / "canon-integrity" / "baseline.tsv"
    baseline.write_text(
        render_baseline(
            [BaselineEntry(duplicate.code, duplicate.canon_id, duplicate.paths, duplicate.fingerprint)],
            ["# test"],
        )
    )
    report = validate(WorkingTreeSnapshot(basic_root))
    assert report.passed
    assert [f.code for f in report.known] == ["canon.duplicate-id"]

    # Changing a baselined record makes the finding blocking again.
    copy.write_text(copy.read_text() + "edited: true\n")
    codes = _codes(basic_root)
    assert {"canon.duplicate-id", "baseline.stale-entry"} <= codes

    # A fixed problem leaves a stale entry that must be removed.
    copy.unlink()
    copy.parent.rmdir()
    assert _codes(basic_root) == {"baseline.stale-entry"}


def test_baseline_rejects_wildcards(basic_root: Path) -> None:
    (basic_root / "canon-integrity" / "baseline.tsv").write_text(
        "canon.duplicate-id\t*\tknowledge/*\t" + "0" * 64 + "\n"
    )
    assert "baseline.invalid-entry" in _codes(basic_root)


def test_legacy_declarations_are_informational(basic_root: Path) -> None:
    legacy = basic_root / "knowledge" / "curriculum" / "curriculum.yaml"
    legacy.parent.mkdir()
    legacy.write_text("id: FIX-CUR-000001\nname: Legacy\n")
    report = validate(WorkingTreeSnapshot(basic_root))
    assert report.passed is False  # its ID isn't reserved yet
    assert {f.code for f in report.findings if f.severity == "info"} == {"canon.legacy-id-declaration"}


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def test_staged_snapshot_ignores_unstaged_and_untracked_files(basic_root: Path) -> None:
    _git(basic_root, "init", "-q")
    _git(basic_root, "-c", "user.email=t@example.com", "-c", "user.name=t", "add", "-A")
    _git(basic_root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "base")

    # Untracked duplicate: must not make the staged check fail.
    write_entity(basic_root, "characters", "FIX-CHR-000001", "untracked-copy", "type: Character\n")
    assert validate(GitIndexSnapshot(basic_root)).passed
    assert not validate(WorkingTreeSnapshot(basic_root)).passed

    # Staged duplicate fails, even if the working copy is later fixed (unstaged).
    staged = write_entity(basic_root, "locations", "FIX-LOC-000001", "staged-copy", "type: Location\n")
    _git(basic_root, "add", str(staged))
    staged.write_text("id: FIX-LOC-000077\ntype: Location\n")
    codes = {f.code for f in validate(GitIndexSnapshot(basic_root)).new_blocking}
    assert "canon.duplicate-id" in codes


def test_cli_exit_codes(basic_root: Path) -> None:
    runner = CliRunner()
    ok = runner.invoke(app, ["integrity", "validate", "--repo", str(basic_root)])
    assert ok.exit_code == 0, ok.output
    write_entity(basic_root, "characters", "FIX-CHR-000001", "copy", "type: Character\n")
    bad = runner.invoke(app, ["integrity", "validate", "--repo", str(basic_root), "--json"])
    assert bad.exit_code == 1
    assert '"passed": false' in bad.output
