"""v1.17.1 -- "Race-Safe Take Directory Reservation". Narrow,
Canon-independent unit coverage for `artwork.pipeline._reserve_take_
directory()`, the fix for a real production bug: `generate_scene_
take()` (and `generate_take()`) previously computed a take id via
`_next_take_id(canon)` and then called `take_dir.mkdir(parents=True,
exist_ok=False)` directly. Two requests that each loaded their own
Canon snapshot at nearly the same moment (a double-click on "Generate
New Version" in Studio, or two producers generating concurrently)
could compute the *same* id and race on `mkdir` -- the loser crashed
with an unhandled `FileExistsError`, which is exactly the traceback a
live user hit against `NUM-ARTTAKE-000067`. `_reserve_take_directory()`
retries through successive candidate ids whenever the directory
already exists, resolving the race without a lock file. These tests
use a minimal fake `Canon` (only `by_type()` is needed by `_next_take_
id()`) rather than a real `CanonLoader`-backed one, following this
package's own convention for testing pipeline logic that doesn't
depend on real Character/Style/Appearance data (see
`test_generate_result_diagnostics.py`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from numeria_forge.artwork.pipeline import (
    TAKE_ID_PREFIX,
    ArtworkPipelineError,
    _reserve_take_directory,
)


class _EmptyCanon:
    """Minimal fake satisfying `_next_take_id()`'s only dependency:
    `canon.by_type("ArtworkTake")` returning an iterable of entities
    with an `.id` attribute. An empty Canon is the common case this
    bug hit -- the crash didn't require any pre-existing takes, just
    two concurrent callers agreeing on the same "next" id."""

    def by_type(self, entity_type: str):
        return []


def test_reserve_take_directory_reserves_but_does_not_create_the_directory(tmp_path: Path) -> None:
    """A6 (canon-write-access-hardening): the folder is created only when
    the take's image and record are committed together in one CanonWrite,
    so a failed generation leaves no empty or half-written folder."""

    take_id, take_dir = _reserve_take_directory(tmp_path, _EmptyCanon(), "some-slug")

    assert take_id == f"{TAKE_ID_PREFIX}-000001"
    assert not take_dir.exists()
    assert take_dir.name == f"{TAKE_ID_PREFIX}-000001-some-slug"


def test_reserve_take_directory_retries_past_a_concurrent_winner(tmp_path: Path) -> None:
    """The exact race from the bug report: two callers each compute
    `_next_take_id()` from the same (empty) Canon snapshot. Before
    this fix, the second call's bare `mkdir(exist_ok=False)` would
    raise `FileExistsError` straight out of `generate_scene_take()`.
    Now it must silently retry to the next id instead."""

    canon = _EmptyCanon()
    slug = "derivative-meets-delta-take-1"

    first_id, first_dir = _reserve_take_directory(tmp_path, canon, slug)
    second_id, second_dir = _reserve_take_directory(tmp_path, canon, slug)

    # IDs come from the ledger, so two callers never get the same one,
    # even though neither creates its folder yet (A6).
    assert first_id != second_id
    assert first_dir != second_dir
    assert second_id == f"{TAKE_ID_PREFIX}-000002"


def test_reserve_take_directory_skips_a_directory_left_by_a_partial_write(
    tmp_path: Path,
) -> None:
    """Reproduces the real orphan this bug left on disk: a directory
    that exists (e.g. because an earlier attempt wrote an image but
    crashed before writing `entity.yaml`, so it was never recorded as
    a real `ArtworkTake` in Canon) must still be treated as taken --
    `_next_take_id()` has no way to know about it (it only scans
    Canon), so the retry loop is what actually protects against
    reusing it."""

    canon = _EmptyCanon()
    slug = "num-scn-000001-illustration-take-11"

    orphan = tmp_path / "artwork-takes" / f"{TAKE_ID_PREFIX}-000001-{slug}"
    orphan.mkdir(parents=True)
    (orphan / "image.png").write_bytes(b"\x89PNG\r\n")

    take_id, take_dir = _reserve_take_directory(tmp_path, canon, slug)

    assert take_id != f"{TAKE_ID_PREFIX}-000001"
    assert take_id == f"{TAKE_ID_PREFIX}-000002"
    assert take_dir != orphan
    assert not take_dir.exists()


def test_reserve_take_directory_raises_pipeline_error_after_bounded_retries(
    tmp_path: Path,
) -> None:
    """A genuine, unrelated filesystem problem (not a race -- 50
    consecutive ids are already taken) must still surface as an
    error, not loop forever. `ArtworkPipelineError` matches the
    exception type every other pipeline-level failure in this module
    raises, so callers (CLI, Studio backend) don't need a new except
    clause to handle it."""

    canon = _EmptyCanon()
    slug = "stuck"
    takes_dir = tmp_path / "artwork-takes"
    for number in range(1, 51):
        (takes_dir / f"{TAKE_ID_PREFIX}-{number:06d}-{slug}").mkdir(parents=True)

    with pytest.raises(ArtworkPipelineError):
        _reserve_take_directory(tmp_path, canon, slug)
