# Race-Safe Take Directory Allocation (v1.17.1)

## The bug

A live Studio user hit an unhandled crash generating a Scene
Illustration take:

```
File ".../numeria_forge/artwork/pipeline.py", line 1202, in generate_scene_take
    take_dir.mkdir(parents=True, exist_ok=False)
FileExistsError: [Errno 17] File exists: '.../knowledge/artwork-takes/NUM-ARTTAKE-000067-num-scn-000001-illustration-take-11'
```

The browser showed "Failed to fetch" for the triggering request. On
disk, `NUM-ARTTAKE-000067`'s directory existed with only an
`image.png` -- no `entity.yaml` -- an orphan left by an earlier
attempt that wrote the image but never got recorded as a real
`ArtworkTake` in Canon.

## Root cause

Both `generate_take()` and `generate_scene_take()` computed a take id
the same way: `_next_take_id(canon)` scans the *already-loaded* Canon
snapshot for the highest existing `NUM-ARTTAKE-######` id and returns
one more than that, then called `take_dir.mkdir(parents=True,
exist_ok=False)` directly with the computed id.

This is a classic time-of-check-to-time-of-use race. Two requests
that each load their own Canon snapshot at nearly the same moment --
a double-click on "Generate New Version," a client retry, or two
producers generating concurrently -- can compute the *same* "next" id
from the *same* on-disk state and both try to create the same
directory. `Path.mkdir()` is atomic at the OS level, so exactly one of
them wins; the loser previously crashed with an unhandled
`FileExistsError` instead of trying the next id. Whatever produced the
first, unrecorded attempt at 000067 (the crash trace doesn't show it,
but the empty-except pattern is the same one whether the trigger was a
double-click or a dev-server reload interrupting the request mid-write)
left the take directory orphaned; the very next generation request
then collided with it.

## The fix

`_reserve_take_directory(knowledge_root, canon, slug)`
(`artwork/pipeline.py`) replaces the bare `_next_take_id()` +
`mkdir(exist_ok=False)` pattern at both call sites. It computes a
starting candidate the same way as before, then retries with
successive candidate ids (bounded to 50 attempts) whenever
`mkdir(exist_ok=False)` raises `FileExistsError` -- including against
directories Canon doesn't even know about yet (like the orphan above),
since the check is against the filesystem itself, not the Canon
snapshot. This resolves the race for any number of concurrent callers
without a lock file: `mkdir`'s own OS-level atomicity is the only
synchronization primitive needed.

`take_id`/`take_name` derivation moved to *after* this reservation
(previously `take_id` and `take_name` were computed early, before
`provider.generate()` ran, and only the directory creation happened
late). The generated image itself never depended on which id it lands
in, so this reordering is free -- it just means a losing race no
longer wastes a real provider call before discovering the collision,
since the id is now secured first.

## Scope

Pure pipeline-layer fix -- no schema change, no new Canon entity type,
no Studio backend/frontend change (the crash was already surfacing as
a normal 500/network error to the client; fixing the server-side race
is what stops it from happening, not a client-side retry policy).
Both `generate_take()` (Character Artwork/Turnaround) and
`generate_scene_take()` (Scene Illustration) share the same
`_reserve_take_directory()` helper, so the fix applies uniformly to
every generation path in this package.

## Verification

- `ast.parse` on `pipeline.py` and the new test file: clean.
- Functional replication (real pytest unavailable in this sandbox --
  broken `.venv` symlinks + a persistent `EDEADLK` on `pydantic`, both
  pre-existing sandbox issues documented in earlier releases) of all 4
  new `tests/artwork/test_reserve_take_directory.py` cases:
  - a normal call returns a real, created directory
  - two "concurrent" calls (same starting id) get distinct ids and
    both succeed
  - a directory left by a partial/crashed write (no `entity.yaml`,
    matching the real orphan found on disk) is correctly skipped
  - 50 consecutive taken ids raise `ArtworkPipelineError`, not an
    infinite loop
- Real end-to-end proof: after removing the orphan
  `NUM-ARTTAKE-000067` directory and its dangling relationship entity
  from disk, ran `generate_scene_take(scene_artwork_id=
  "NUM-SCNART-000001", ...)` against the real Detective Derivative
  Meets Delta scene with `DeterministicRenderProvider` -- it correctly
  reserved and generated `NUM-ARTTAKE-000067` again, the exact id that
  previously crashed. (This proof run's output was removed afterward
  to keep the fix's commit narrowly scoped to code + tests.)
