# Governed Production Assets (v0.94.0)

## What this is

Before this release, a governed handler's own output was known only
as a `HandlerResult.artifact_paths` string, printed once and then
gone once its `ProductionJob` record aged out of the operational
store (`var/`, never Canon):

    export_reel
        -> MP4 file
        -> ProductionJob result (transient)

This release makes every concrete output of a governed action a
first-class, durable Canon record instead:

    export_reel
        -> MP4 file
        -> ProductionAsset
        -> linked to Production, source entity, source job, and
           checksum -- answers "what exists, who made it, is it
           current" long after the job itself is forgotten

No publishing to YouTube, websites, stores, or learning platforms is
in scope here -- this release is entirely about governing outputs
that already exist on disk, not distributing them anywhere new.

## 1. The `ProductionAsset` entity

Registered in `domain/canon/prefixes.py` (`NUM-PRODASSET`), required
fields `id`/`name`/`type`/`status`/`version`/`slug`/`production`/
`asset_kind`/`path`/`sha256`/`size_bytes`/`source_action`/`state`. A
real recorded example (from this release's own sandbox verification,
against Detective Derivative's actual reel export):

```yaml
id: NUM-PRODASSET-000002
name: NUM-ANIMDIR-000001 -- Reel Export
type: ProductionAsset
status: CANON
version: 1.0.0
slug: num-animdir-000001-reel-export

asset_kind: reel-export
media_type: video/mp4

path: build/reels/NUM-REEL-000001/animations/NUM-ANIMDIR-000001.mp4
sha256: 297cef1464a70c71...
size_bytes: 4238504
duration_seconds: 104.5

production: {id: NUM-PROD-000001}
source_action: export_reel
source_job_id: job-4defbeb03672

created_at: '2026-07-27T22:58:03Z'
created_by: cli-user

state:
  lifecycle: generated
  current: true
```

`path`/`sha256`/`size_bytes` are computed from a file `record_asset()`
already confirmed exists on disk -- this type describes an artifact,
it never contains one. `path` is stored relative to the repository
root (the parent of `knowledge/`), since real assets live under
`build/` and `knowledge/`, siblings of each other -- a
`knowledge_root`-relative path could never express a `build/...`
location.

## 2. Supported asset kinds (v1 -- narrow, per spec)

Implemented, one per governed handler in `production/handlers.py`:

- `reel-export` -- `export_reel_mp4()`'s MP4, derived from the
  `AnimationDirection` the export ran against.
- `animation-readiness-report` -- new in this release.
  `_review_animation_handler()` used to be purely read-only with no
  artifact at all; it now writes its own readiness diagnostics to a
  real JSON file
  (`<compiled_root>/<reel_id>/animations/<direction_id>-readiness.json`)
  before recording it, since a `ProductionAsset` must describe a file
  that exists -- there was nothing to record until this handler
  started producing something.
- `artwork-take-output` -- the PNG `artwork.pipeline.generate_take()`
  writes, derived from the new `ArtworkTake` itself.
- `voice-take-output` -- the WAV `voice.pipeline.generate_take()`
  writes, derived from the new `VoiceTake` itself.

Deliberately not implemented this release (optional per spec, "only
if already represented cleanly"): `book-render` (Book HTML/PDF output
-- a real candidate for a future pass, deferred to keep this release's
diff to the four handlers that already exist), `production-report`,
`thumbnail`, `subtitle-file` -- none of these have an existing
single-file governed output today to point `record_asset()` at
without first building the thing that produces them, which is out of
this release's scope.

## 3. Relationship model

```
Production --HAS_PRODUCTION_ASSET--> ProductionAsset
ProductionAsset --DERIVED_FROM--> AnimationDirection | ArtworkTake | VoiceTake | Reel | Book
ProductionAsset --SUPERSEDES--> ProductionAsset
```

All three registered in `knowledge/ontology/relationship-types.yaml`,
`category: production`, the same dual-modeled shape (a formal edge
plus the asset's own embedded `production`/`derived_from` pointer
fields) `HAS_REEL`/`HAS_ANIMATION_DIRECTION`/`HAS_PRODUCTION` already
established. `DERIVED_FROM`'s target list includes `Reel`/`Book` ahead
of need, for the deferred `book-render` kind.

**`GENERATED_FROM_JOB` is deliberately not a graph edge.** Every
relationship type in this Foundation's ontology connects two Canon
entity types. A `ProductionJob` is not Canon -- `production/jobs.py`
writes it to the operational store (`var/`), a decision this
Foundation made in v0.87.0 and hasn't revisited. Provenance is instead
a plain `source_job_id` string field on `ProductionAsset` itself:
enough to look the job up while it still exists, without requiring it
to exist forever, and without inventing a Canon record for something
consistently treated as operational.

## 4. Recording: `numeria_forge.production.assets`

`record_asset()` -- the one entry point every handler calls -- verifies
the file exists, hashes it (sha256, streamed in 1 MB chunks), writes
the asset's `entity.yaml` plus its `HAS_PRODUCTION_ASSET` edge
(always) and `DERIVED_FROM` edge (when a source entity is given), then
**supersedes** every other `ProductionAsset` already `state.current:
true` for the exact same `(production, asset_kind)` pair -- flips
`state.current` to `false`, `state.lifecycle` to `"superseded"` (the
same read/mutate/write-in-place pattern `artwork.pipeline.
_rewrite_take()`/`voice.pipeline._rewrite_take()` already established
for flipping `approval_status`/`published`), and records a
`SUPERSEDES` edge from the new asset to the one it replaced. At most
one asset of a given kind is ever current per Production; the
Production's own full asset history stays queryable via
`list_assets()`.

Reuses `commands._workspace_shared`'s `next_entity_id`/
`next_relationship_id`/`slugify`/`write_entity` rather than writing a
third private copy of that id-assignment logic (the pattern
`artwork/pipeline.py`/`voice/pipeline.py` each independently
reimplemented before this shared helper existed) -- an explicit,
documented deviation from that precedent, not an oversight; see
`assets.py`'s own module docstring.

## 5. Handler wiring

Every handler that writes a real file now calls `record_asset()`
immediately after, via a new shared `_record_asset_or_raise()`
helper in `handlers.py`. Recording happens *after* the underlying
pipeline call already succeeded, and a recording failure is treated
as part of that same execution failure (wrapped into
`ProductionActionHandlerError`, the same way every pipeline-specific
error already is) -- an unrecorded artifact is exactly the gap this
release exists to close, so it's never silently swallowed.

`classic` handlers (`export_reel`, `review_animation`) previously
didn't require `context.knowledge_root` -- both now do, gated by the
same defensive `if context.knowledge_root is None: raise ...` check
`artwork.generate`/`voice.generate` already used. In practice this is
already satisfied: `forge production worker run` has resolved and
threaded `knowledge_root` through to every handler, classic or
parameterized, since v0.92.0's own fix (see that command's inline
comment); this release doesn't change what the CLI passes, only what
the classic handlers now require it for.

## 6. `forge production asset list` / `asset inspect`

New `asset` sub-app under `forge production`, mirroring the existing
`worker`/`jobs`/`job` sub-commands' exact shape (`--path`/`--json`,
Rich console output, `[bold red]Error:[/bold red]` + exit 1 on
failure):

- `forge production asset list <production_id> [--asset-kind K]
  [--current-only]` -- every recorded asset, oldest first.
- `forge production asset inspect <asset_id> [--verify]` -- one
  asset's full provenance; `--verify` re-hashes the file on disk and
  reports whether it still matches the recorded `sha256`.

## 7. `ProductionAssetValidator` (opt-in, WARNING)

Registered in the default validator registry, `default_enabled=False`
-- the same "opt-in until real content volume exists" convention every
other production-pipeline-state validator in this codebase follows.
Checks: the file at `path` exists and its real sha256 matches the
recorded one (catches drift -- a file moved, regenerated outside
`record_asset()`, or deleted after the fact); at most one
`state.current: true` asset per `(production, asset_kind)` (catches a
hand-edited record, since `record_asset()` itself already enforces
this at write time); `production`/`derived_from` pointers resolve to
real Canon entities of the expected type.

## What stays out

- **Publishing** (YouTube, websites, stores, learning platforms) --
  explicitly out of scope per the spec; this release governs outputs
  that already exist, it doesn't distribute them anywhere new.
- **`book-render`/`production-report`/`thumbnail`/`subtitle-file`
  asset kinds** -- optional per the spec's own "only if already
  represented cleanly" framing; none has an existing single-file
  governed output today without first building the thing that
  produces it.
- **A Studio UI panel for browsing ProductionAssets** -- the spec's
  own scope is Canon + CLI; `forge production asset list/inspect`
  is the read surface this release ships. A Production Studio panel
  surfacing this (the natural next step, mirroring how Job History
  was named "the next major UI milestone" in a prior review) is real
  future work, not attempted here.
- **Retroactively recording assets for prior releases' own
  proof-of-concept outputs** (the reel MP4/ArtworkTake/VoiceTake
  already sitting in this repo from v0.76-92.0's own verification
  runs) -- `record_asset()` works on any already-existing file, so
  this is possible, but backfilling history for outputs that predate
  this governance layer is a data-migration decision, not something
  this release does unprompted.

## Verification

- **Real runtime execution against Detective Derivative**: this
  release's own Python domain code (`assets.py`, `handlers.py`,
  `production_assets.py`) was actually imported and executed against
  a sandboxed copy of the real Canon (`/tmp`, never the repo itself,
  matching v0.92-93.1's own verification convention) -- not simulated:
  - All four handlers (`review_animation`, `export_reel`,
    `artwork.generate`, `voice.generate`) run end-to-end against
    `NUM-PROD-000001`'s real `NUM-ANIMDIR-000001`/eligible Artwork/
    VoiceLine targets, each producing a real file (a 727-byte JSON
    report, a genuine 4.2 MB MP4 via real `ffmpeg`, a real 256x256 PNG,
    a real WAV) and a real `ProductionAsset` record.
  - Every recorded asset's `verify_asset()` returned `True` --
    real sha256/size_bytes match the real file on disk.
  - Supersession: running `export_reel` a second time correctly
    flipped the first `reel-export` asset to
    `state: {current: false, lifecycle: superseded}`, added a
    `SUPERSEDES` edge, and left exactly one `current: true` asset --
    the invariant `ProductionAssetValidator` also checks.
  - Three negative-path checks, each raising `ProductionAssetError`
    with the right message: an unsupported `asset_kind`, a file that
    doesn't exist, and an unresolvable `production_id`.
  - A tampered-file check: hand-editing a recorded asset's file after
    recording produced exactly one `canon.production-assets.
    checksum-mismatch` WARNING from `ProductionAssetValidator`, and
    nothing else.
  - The real repository's own `knowledge/`/`build/` were confirmed
    untouched (`git status --porcelain`) after every test -- all
    writes landed in the `/tmp` sandbox only.
- **`ast.parse`**: every new/edited Python file (`prefixes.py`,
  `assets.py`, `handlers.py`, `commands/production.py`,
  `validation/production_assets.py`, `validation/registry.py`) parses
  cleanly.
- **CLI (`forge production asset list/inspect`)**: verified at the
  function level (`list_assets()`/`get_asset()`/`verify_asset()`, the
  exact calls the CLI commands make) rather than through the actual
  `forge` executable -- this sandbox has no network access to install
  `typer` outside the repo's own `.venv`, and that `.venv`'s symlinked
  interpreter doesn't resolve inside this environment. The CLI layer
  itself is a thin, `ast.parse`-clean pass-through matching every
  other `forge production` sub-command's exact structure; not a gap
  in what was actually exercised, just in which layer exercised it.
