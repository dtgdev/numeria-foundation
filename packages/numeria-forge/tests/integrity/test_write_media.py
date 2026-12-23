"""A6 (Canon Write Access Hardening): ``CanonWrite.write_media`` and the
orphan-media report. Synthetic FIX- roots under the OS temp folder only."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from typer.testing import CliRunner

from numeria_forge.integrity import CanonWrite, CanonWriteRejected, recover_incomplete_writes
from numeria_forge.integrity.journal import CRASH_ENV, journal_files
from numeria_forge.integrity.snapshot import WorkingTreeSnapshot
from numeria_forge.integrity.validator import ORPHAN_MEDIA, validate

from integrity_helpers import entity_yaml

PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4
TAKE = "FIX-ARTTAKE-000001"


def _files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted((root / "knowledge").rglob("*"))
        if p.is_file()
    }


def _take_folder(root: Path) -> Path:
    return root / "knowledge" / "artwork-takes" / f"{TAKE}-fix"


def test_media_and_record_are_committed_together(basic_root: Path) -> None:
    folder = _take_folder(basic_root)
    with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
        take = write.allocate_for_type("ArtworkTake")
        folder = basic_root / "knowledge" / "artwork-takes" / f"{take}-fix"
        write.write_media(folder / "image.png", PNG)
        write.create_file(folder / "entity.yaml", entity_yaml(take, "ArtworkTake", "Take"))
    assert (folder / "image.png").read_bytes() == PNG
    assert (folder / "entity.yaml").is_file()
    report = validate(WorkingTreeSnapshot(basic_root), check_media=True)
    assert report.passed
    assert not [f for f in report.findings if f.code == ORPHAN_MEDIA]


def test_an_exception_in_the_block_leaves_no_media_and_no_folder(basic_root: Path) -> None:
    before = _files(basic_root)
    folder = _take_folder(basic_root)
    with pytest.raises(RuntimeError):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.write_media(folder / "image.png", PNG)
            raise RuntimeError("FIX: provider failed after staging")
    assert _files(basic_root) == before
    assert not folder.exists()


def test_a_rejected_write_leaves_no_media(basic_root: Path) -> None:
    """The record would duplicate an existing ID, so validation refuses the
    whole write; the staged image must not land either."""

    before = _files(basic_root)
    folder = _take_folder(basic_root)
    with pytest.raises(CanonWriteRejected):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.write_media(folder / "image.png", PNG)
            write.create_file(folder / "entity.yaml", entity_yaml("FIX-CHR-000001", "Character", "Duplicate"))
    assert _files(basic_root) == before
    assert not folder.exists()


def test_replacing_media_is_restored_when_the_write_fails(basic_root: Path) -> None:
    folder = basic_root / "knowledge" / "characters" / "FIX-CHR-000001-ada"
    (folder / "image.png").write_bytes(b"old picture")
    with pytest.raises(RuntimeError):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.write_media(folder / "image.png", PNG)
            raise RuntimeError("FIX")
    assert (folder / "image.png").read_bytes() == b"old picture"
    with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
        write.write_media(folder / "image.png", PNG)
    assert (folder / "image.png").read_bytes() == PNG


@pytest.mark.parametrize(
    "relative,reason",
    [
        ("knowledge/characters/FIX-CHR-000001-ada/entity.yaml", "not a media file"),
        ("knowledge/characters/FIX-CHR-000001-ada/notes.txt", "not a media file"),
        ("var/outside.png", "outside the Canon root"),
    ],
)
def test_write_media_refuses_records_other_files_and_paths_outside_the_canon(
    basic_root: Path, relative: str, reason: str
) -> None:
    before = _files(basic_root)
    with pytest.raises(CanonWriteRejected, match=reason):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.write_media(basic_root / relative, PNG)
    assert _files(basic_root) == before
    assert not (basic_root / "var" / "outside.png").exists()


def test_write_media_refuses_a_symlink(basic_root: Path, tmp_path: Path) -> None:
    target = tmp_path / "elsewhere.png"
    target.write_bytes(b"outside")
    link = basic_root / "knowledge" / "characters" / "FIX-CHR-000001-ada" / "image.png"
    link.symlink_to(target)
    with pytest.raises(CanonWriteRejected, match="symlink"):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.write_media(link, PNG)
    assert target.read_bytes() == b"outside"


def test_a_corrupted_prepared_copy_is_refused_before_anything_lands(
    basic_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CanonWrite reads each prepared file back before committing (the
    artwork pipeline's readback-checksum rule, now for every write)."""

    from numeria_forge.integrity import writer

    real = writer.write_new_file

    def truncating(path, data, *args, **kwargs):
        return real(path, data[:-1] if data == PNG else data, *args, **kwargs)

    monkeypatch.setattr(writer, "write_new_file", truncating)
    before = _files(basic_root)
    with pytest.raises(CanonWriteRejected, match="doesn't match"):
        with CanonWrite(basic_root / "knowledge", id_prefix="FIX") as write:
            write.write_media(_take_folder(basic_root) / "image.png", PNG)
    assert _files(basic_root) == before
    assert not journal_files(basic_root)


CHILD = textwrap.dedent(
    """
    import sys
    from pathlib import Path
    sys.path.insert(0, {helpers!r})
    from integrity_helpers import entity_yaml
    from numeria_forge.integrity import CanonWrite

    root = Path(sys.argv[1])
    png = bytes.fromhex(sys.argv[2])
    with CanonWrite(root / "knowledge", id_prefix="FIX") as write:
        take = write.allocate_for_type("ArtworkTake")
        folder = root / "knowledge" / "artwork-takes" / f"{{take}}-fix"
        write.write_media(folder / "image.png", png)
        write.create_file(folder / "entity.yaml", entity_yaml(take, "ArtworkTake", "Take"))
    print("completed")
    """
).format(helpers=str(Path(__file__).parent))


def _run(root: Path, crash_at: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env[CRASH_ENV] = crash_at
    script = root.parent / "media-child.py"
    script.write_text(CHILD)
    return subprocess.run(
        [sys.executable, str(script), str(root), PNG.hex()], capture_output=True, text=True, env=env, timeout=60
    )


@pytest.mark.parametrize("point", ["prepared", "journal-pending", "ledger-appended", "applied-1", "applied-mid", "applied-last"])
def test_killed_before_the_marker_leaves_no_media(basic_root: Path, point: str) -> None:
    before = _files(basic_root)
    result = _run(basic_root, point)
    assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr
    recover_incomplete_writes(basic_root / "knowledge")
    assert _files(basic_root) == before
    assert not (basic_root / "knowledge" / "artwork-takes").exists() or not any(
        (basic_root / "knowledge" / "artwork-takes").iterdir()
    )
    assert not journal_files(basic_root)


@pytest.mark.parametrize("point", ["complete-renamed", "complete-marked", "cleanup-started", "journal-removed"])
def test_killed_after_the_marker_keeps_media_and_record(basic_root: Path, point: str) -> None:
    result = _run(basic_root, point)
    assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr
    recover_incomplete_writes(basic_root / "knowledge")
    images = list((basic_root / "knowledge" / "artwork-takes").glob("*/image.png"))
    assert len(images) == 1
    assert images[0].read_bytes() == PNG
    assert (images[0].parent / "entity.yaml").is_file()
    assert not journal_files(basic_root)
    assert validate(WorkingTreeSnapshot(basic_root), check_media=True).passed


def test_validate_reports_an_orphan_media_file(basic_root: Path) -> None:
    orphan = basic_root / "knowledge" / "artwork-takes" / "FIX-ARTTAKE-000009-left-behind" / "image.png"
    orphan.parent.mkdir(parents=True)
    orphan.write_bytes(PNG)
    # A media file beside its record is not an orphan.
    (basic_root / "knowledge" / "characters" / "FIX-CHR-000001-ada" / "image.png").write_bytes(PNG)

    report = validate(WorkingTreeSnapshot(basic_root), check_media=True)
    orphans = [f for f in report.findings if f.code == ORPHAN_MEDIA]
    assert [f.paths for f in orphans] == [("knowledge/artwork-takes/FIX-ARTTAKE-000009-left-behind/image.png",)]
    assert report.passed  # information only; nothing is deleted
    assert orphan.read_bytes() == PNG
    # Without check_media (the per-write check) it isn't scanned.
    assert not [f for f in validate(WorkingTreeSnapshot(basic_root)).findings if f.code == ORPHAN_MEDIA]


def test_forge_integrity_validate_reports_the_orphan(basic_root: Path) -> None:
    from numeria_forge.cli import app

    orphan = basic_root / "knowledge" / "voice-takes" / "FIX-VOICETAKE-000003-left" / "audio.wav"
    orphan.parent.mkdir(parents=True)
    orphan.write_bytes(b"RIFF....WAVE")
    result = CliRunner().invoke(app, ["integrity", "validate", "--repo", str(basic_root), "--json"])
    assert result.exit_code == 0, result.stdout
    assert ORPHAN_MEDIA in result.stdout
    assert "voice-takes/FIX-VOICETAKE-000003-left/audio.wav" in result.stdout
