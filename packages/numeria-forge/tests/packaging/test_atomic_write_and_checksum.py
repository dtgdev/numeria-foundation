"""Unit tests for `write_atomic`/`sha256_of_file` (v0.23.0)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from numeria_forge.packaging.atomic_write import write_atomic
from numeria_forge.packaging.checksum import sha256_of_file


def test_write_atomic_creates_the_file_with_the_given_content(tmp_path: Path) -> None:
    destination = tmp_path / "out.txt"

    write_atomic(destination, "hello world")

    assert destination.read_text() == "hello world"


def test_write_atomic_leaves_no_temp_file_behind(tmp_path: Path) -> None:
    destination = tmp_path / "out.txt"

    write_atomic(destination, "content")

    leftovers = [p for p in tmp_path.iterdir() if p != destination]
    assert leftovers == []


def test_write_atomic_overwrites_existing_content(tmp_path: Path) -> None:
    destination = tmp_path / "out.txt"
    destination.write_text("old")

    write_atomic(destination, "new")

    assert destination.read_text() == "new"


def test_sha256_of_file_matches_hashlib(tmp_path: Path) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"some bytes to hash" * 1000)

    expected = hashlib.sha256(path.read_bytes()).hexdigest()

    assert sha256_of_file(path) == expected


def test_sha256_of_file_is_stable_across_calls(tmp_path: Path) -> None:
    path = tmp_path / "data.txt"
    path.write_text("stable content")

    assert sha256_of_file(path) == sha256_of_file(path)
