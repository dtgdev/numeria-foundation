# Asset Versioning & Lifecycle (v0.95.0)

## What this is

v0.94.0 already made every governed handler's real output a durable
`ProductionAsset` Canon record, and its `record_asset()` already
auto-superseded a prior `current` asset of the same `(production,
asset_kind)` pair. What it didn't have was the rest of this type's
own lifecycle -- a `ProductionAsset` could only ever be `generated`
or `superseded`, with no notion of integrity re-checks, sign-off, or
retirement being *governed* transitions rather than just fields
anyone could set.

This release completes the five-state lifecycle:

```
generated -> verified -> approved -> superseded -> archived
```

Each arrow past `generated` is now a real function, not a bare field
write: `mark_verified()`, `approve_asset()`, `archive_asset()`. Each
refuses an invalid jump. `record_asset()`'s own automatic
supersession is unchanged -- an asset can be superseded from *any*
prior stage (`generated`, `verified`, or `approved`), since being
replaced by a newer revision has nothing to do with whether the old
one was ever verified or approved.

## 1. The governed transitions

All three live in `numeria_forge.production.assets`, alongside
`record_asset()`/`list_assets()`/`get_asset()`/`verify_asset()` from
v0.94.0:

- **`mark_verified(knowledge_root, asset_id, *, verified_by=None)`**
  -- `generated` -> `verified`. Re-hashes the file at the asset's
  recorded `path` via the existing `verify_asset()`; refuses the
  transition outright if the checksum no longer matches, or if the
  asset is already `superseded`/`archived` (a retired revision isn't
  a meaningful target for "is this still current"). Idempotent on an
  already-`verified`/`approved` asset -- each call re-confirms
  integrity and refreshes `verified_at`/`verified_by` without
  regressing `state.lifecycle`.
- **`approve_asset(knowledge_root, asset_id, *, approved_by, note=None)`**
  -- `verified` -> `approved` only. Refuses an asset that hasn't been
  verified yet -- the same "approval requires a prior gate" shape
  `artwork.pipeline.approve_take()` already enforces via
  `validation.passed`. Refuses a `superseded`/`archived` asset too:
  approving a retired revision after the fact would misrepresent it
  as the Production's current sign-off. Idempotent no-op if already
  `approved`.
- **`archive_asset(knowledge_root, asset_id, *, archived_by=None)`**
  -- `superseded` -> `archived`, the lifecycle's own terminal state.
  Refuses any asset that is still `current`, whatever its lifecycle
  stage -- archiving is for retired revisions only, never the live
  one. Idempotent no-op if already `archived`.

All three raise `ProductionAssetError` (the same exception
`record_asset()` already used) for an unknown asset id or an invalid
source state, and all three return the refreshed `CanonEntity` after
rewriting `entity.yaml` in place -- the same read/mutate/write
pattern `_mark_superseded()` already established, now generalized
into a shared `_rewrite_state()` helper all four transitions
(including supersession itself) call through.

A real recorded example after a full `generated -> verified ->
approved -> superseded -> archived` run:

```yaml
state:
  lifecycle: archived
  current: false
  verified_at: '2026-07-28T04:45:57Z'
  verified_by: qa-bot
  approved_at: '2026-07-28T04:46:10Z'
  approved_by: producer-1
  approval_note: looks good
  superseded_at: '2026-07-28T04:46:18Z'
  superseded_by: NUM-PRODASSET-000003
  archived_at: '2026-07-28T04:46:24Z'
  archived_by: qa-bot
```

## 2. `asset_history()`

New read API: the full, ordered revision chain for one `(production_id,
asset_kind)` pair, oldest first, each entry numbered `revision` (1,
2, 3, ...) -- richer than filtering `list_assets()` yourself, and
matching the "revision browser" language the v0.96.0 Studio spec
already uses. Each `AssetHistoryEntry` carries every lifecycle
timestamp plus `superseded_by`, which is now recorded on the *old*
asset at the moment `record_asset()` supersedes it (`state.
superseded_by` / `state.superseded_at`), not just inferred after the
fact from a `SUPERSEDES` relationship file.

```
rev=1  NUM-PRODASSET-000001  superseded  ->  NUM-PRODASSET-000002
rev=2  NUM-PRODASSET-000002  archived    ->  NUM-PRODASSET-000003
rev=3  NUM-PRODASSET-000003  generated   (current)
```

At most one entry has `current: true` -- the same invariant
`record_asset()`/`ProductionAssetValidator` already enforce at write
time; `asset_history()` doesn't re-derive it, it just surfaces
`state.current` per entry.

## 3. `ProductionAssetValidator` -- three new checks

Still opt-in, still `WARNING`-only, same reasoning as v0.94.0. New
in this release:

- **`canon.production-assets.invalid-lifecycle`** -- `state.lifecycle`
  isn't one of the five real values. Catches a hand-edited or stray
  record.
- **`canon.production-assets.ungoverned-approval`** -- an `approved`
  asset with no `verified_at`. `approve_asset()` itself already
  refuses to approve anything that isn't `verified` first, so a
  record in this state could only exist via a hand-edit that
  bypassed the governed transition -- exactly the "approval
  transitions are governed" acceptance criterion this release's spec
  calls out, checked read-only.
- **`canon.production-assets.archived-but-current`** -- an `archived`
  asset with `state.current: true`. `archive_asset()` itself already
  refuses a still-current asset, so this too only catches a
  hand-edited inconsistency.

## 4. CLI: `forge production asset verify/approve/archive/history`

Four new subcommands under the existing `asset` sub-app, matching
`list`/`inspect`'s exact shape (`--path`/`--json`, Rich console
output, `[bold red]Error:[/bold red]` + exit 1 on failure):

- `forge production asset verify <asset_id> [--verified-by NAME]`
- `forge production asset approve <asset_id> --approved-by NAME [--note TEXT]`
- `forge production asset archive <asset_id> [--archived-by NAME]`
- `forge production asset history <production_id> --asset-kind KIND`

## What stays out

Per the spec's own out-of-scope list: no Studio visualization (no
Production Studio Assets panel -- that's v0.96.0), no publishing
integration, no AI involvement in verification or approval decisions
-- every transition here requires an explicit caller-supplied
`approved_by`/`verified_by`/`archived_by`, never an automated actor.

## Verification

Real runtime execution against Detective Derivative's actual
`NUM-PROD-000001`, in the same sandboxed-copy convention prior
releases used (`/tmp`, never the repo itself):

- Ran `export_reel` three times to build a real three-revision chain.
- `mark_verified()` correctly advanced a fresh `generated` asset to
  `verified`, refreshing `verified_at`/`verified_by`.
- `approve_asset()` correctly refused an unverified asset
  (`ProductionAssetError`), then succeeded once the asset was
  verified, recording `approved_by`/`approval_note`.
- `archive_asset()` correctly refused a still-current `approved`
  asset, then succeeded once that asset had been superseded by a
  third export -- confirming supersession still fires from an
  `approved` source state, not just `generated`.
- Idempotency: re-archiving an already-archived asset was a
  confirmed no-op (didn't overwrite `archived_by`).
- `mark_verified()` correctly refused on an already-`archived` asset.
- `asset_history()` returned all three revisions in strict ascending
  `revision` order with exactly one `current: true` entry and correct
  `superseded_by` chaining.
- `ProductionAssetValidator` ran clean (0 diagnostics) against the
  well-formed post-lifecycle state, then correctly raised
  `canon.production-assets.ungoverned-approval` after a hand-edited
  record set `lifecycle: approved` with `verified_at` stripped.
- The real repository's own `knowledge/`/`build/` were confirmed
  untouched (`git status --porcelain`) after the run -- all writes
  landed in the `/tmp` sandbox only.
- `ast.parse`: all three touched files (`assets.py`,
  `domain/canon/validation/production_assets.py`,
  `commands/production.py`) parse cleanly.
- CLI verified at the function level (`mark_verified()`/
  `approve_asset()`/`archive_asset()`/`asset_history()`, the exact
  calls the new subcommands make), same limitation as v0.94.0's own
  CLI verification note: no network access in this sandbox to
  install `typer` outside the repo's own `.venv`.
