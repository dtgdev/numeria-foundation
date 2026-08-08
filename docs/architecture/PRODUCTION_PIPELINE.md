# Production Pipeline (v5.0.0)

"Numeria Production Pipeline" gives a creator a real, governed answer to two
questions a Production Workspace could not answer before this release: *is
this Book's Story/Artwork/Voice actually done?*, and *has this Book been
released, and under what version?* Both answers come from real Canon state,
never a fabricated percentage or a checkbox nobody wired to anything.

## The gap this closes

`resolver.resolve_production()` (v0.85.0) rolls up Story/Artwork/Voice by
calling `resolve_book()`, which only resolves for a picture-book Book (one
with `page_ids` -> `BookPage` entities). A Story-Architect / manuscript Book
(no `page_ids` -- its Scenes carry `draft` text directly, see v4.40.0) makes
`resolve_book()` raise `BookCompositionError`, which the resolver already
catches -- so Story/Artwork/Voice sit permanently at "not started" for every
manuscript Book, even a fully-written one. Confirmed against real Canon
during this release: "Vector: Finding the Way Home" (`NUM-BOOK-000005`, 8
Scenes, all 8 with `draft` text) reported 0% Story before this release.

This isn't a bug in `resolve_production()` -- it faithfully reports what
`resolve_book()` told it. It's a gap in what `resolve_book()` can see at
all: `BookPage` isn't the only shape a Book's production state lives in.

## Departments, resolved Scene-native

`numeria_forge.production.scene_pipeline` reads Story/Artwork/Voice directly
off each Scene, never through `resolve_book()`/`BookPage`:

- **Story** -- `Scene.draft` (manuscript) or any `Narration.text` pointed at
  the Scene (picture-book, v0.73.0). Either counts as "written"; neither is
  more canonical than the other. A Scene is `READY` once it has one.
- **Artwork** -- every `SceneArtwork` whose `scene.id` points at the Scene
  (v1.6.6). `NOT_STARTED` if none exist, `IN_PROGRESS` if some exist but
  lack a `published_take`, `READY` once every one is published.
- **Voice** -- every `Narration` for the Scene, resolved through its own
  `VoiceLine` -> `VoiceTake` chain (v0.64.0). Same three-state logic as
  Artwork, checking `published` on the `VoiceTake`.

`resolve_book_department_progress(book_id, query=...)` rolls every Scene
belonging to a Book up into a `DepartmentSummary` per department: real
`ready_count`/`total_count`, a `percent` property computed as
`round(100 * ready_count / total_count)` -- never estimated, never a
hardcoded number -- and a `started` flag (any Scene beyond `NOT_STARTED`).

This module is deliberately independent of `resolver.py`. It does not
replace the Book-Composition-aware Story/Artwork/Voice stages
`resolve_production()` computes for a picture-book Production -- those
correctly reflect page/layout/narration-approval concerns `resolve_book()`
alone knows about. It exists so a Production rooted at *either* Book shape
gets a real answer, and `release.py` (below) is what actually consumes it.

## The Release Ceremony

A creator decides a Book is ready, names a version, and a governed write
records that decision on the Production entity itself.

**Four gates**, re-evaluated fresh immediately before every write (never
trusting a caller's prior readiness check -- the same discipline
`production.worker.revalidate_and_run()` established for job execution):

1. **Story** -- always required. Every Scene belonging to the Book must be
   `READY`.
2. **Artwork** -- required only if illustration has been *started* for this
   Book (`DepartmentSummary.started`). A pure-manuscript Book that has never
   had illustration work begun is not penalized for a department nobody has
   touched.
3. **Voice** -- same "required only if started" rule, mirrored.
4. **Canon-valid** -- no ERROR-severity diagnostic among the Book's own
   per-Scene production diagnostics. Deliberately *not* a full
   `CanonValidatorRegistry` sweep -- that would couple a Book-scoped release
   decision to unrelated Canon-wide findings; `ProductionPipelineValidator`
   (below) is the right place for whole-Canon governance checks, run
   separately by `forge validate`.

`evaluate_release_readiness(production_id, query=...)` returns a
`ReleaseReadiness` (four `ReleaseGate`s plus an overall `ready` property --
`True` only if every *required* gate passed). `release_book(production_id,
version, released_by=..., query=...)` re-evaluates readiness, refuses if any
required gate hasn't passed or if `version` exactly repeats one already in
the Production's own history, then rewrites the Production's `entity.yaml`
in place: a `release` block (current) plus an appended `release_history`
entry -- the identical read/mutate/write-in-place shape
`production.assets._rewrite_state()` already established.

```yaml
release:
  version: "1.0"
  released_at: "2026-08-07T14:32:00Z"
  released_by: "dawit"
  gates:
    - {name: story, required: true, passed: true}
    - {name: artwork, required: true, passed: true}
    - {name: voice, required: true, passed: true}
    - {name: canon-valid, required: true, passed: true}
release_history:
  - {version: "1.0", released_at: "...", released_by: "...", gates: [...]}
```

### Versioning

No auto-incrementing semver. The creator supplies `version` as a plain
string (e.g. `"1.0"`, `"draft-3"`); `release_book()` only refuses a version
that exactly repeats one already recorded, so accidental double-releases
under the same label are still caught deterministically without imposing a
numbering scheme nobody asked for.

### Timestamps

`released_at` is a real wall-clock UTC timestamp (`_utc_now_iso()`), unlike
authored-content fields elsewhere in this codebase where git history stands
in for provenance (see `HERO_IDENTITY.md`). A release is a governed state
*transition* -- the same category of event
`production.assets.approve_asset()`/`mark_verified()` already timestamp --
not an authored field a diff already tells the whole story of.

## Validation: `ProductionPipelineValidator`

Opt-in (`default_enabled=False`, registered as
`canon.production-pipeline.integrity`), checking the *integrity* of the
Scene-native production graph and drift in a Production's own
`release`/`release_history` fields -- a pipeline-integrity layer one level
above authoring completeness, mirroring `ProductionAssetValidator`'s own
shape:

1. `canon.production-pipeline.orphaned-scene-artwork` -- a
   `SceneArtwork.scene.id` that doesn't resolve to a real `Scene`.
2. `canon.production-pipeline.orphaned-narration` -- a `Narration.scene.id`
   that doesn't resolve to a real `Scene`.
3. `canon.production-pipeline.duplicate-scene-artwork` -- more than one
   `SceneArtwork` record for the same `(scene, category)` pair.
4. `canon.production-pipeline.duplicate-release-version` -- a Production's
   `release_history` contains the same `version` twice.
   `release_book()` itself refuses this at write time, so a duplicate here
   can only mean a hand-edited record.
5. `canon.production-pipeline.release-broken-chain` -- a Production has a
   `release` recorded, but at least one Scene belonging to its Book has
   neither `draft` text nor any Narration text -- i.e. the Book was
   released, then a Scene's story content was subsequently cleared.

All WARNING, not ERROR -- `release_book()`'s own hard gates already prevent
most of these states through normal use, so nothing here is build-blocking
yet. Verified against the real Canon this release: zero
`canon.production-pipeline.*` findings, confirming the current data is
clean, and confirmed the opt-in validator produces zero leakage into the
default `forge validate` profile.

## Dependency graph

```
Scene.draft / Narration.text  --\
SceneArtwork.scene            ---> resolve_scene_production()
Narration.scene -> VoiceLine       (per-Scene status)
  -> VoiceTake.published        --/
        |
        v
resolve_book_department_progress()   (per-Book roll-up: 3 DepartmentSummary)
        |
        v
evaluate_release_readiness()   (4 gates, re-evaluated fresh)
        |
        v
release_book()   (governed write: Production.release + release_history)
```

## Package model

No separate `ProductionRelease`/`ReleaseManager` entity type. A `release`
block plus a `release_history` list live directly on the Production entity,
mirroring the "roll-up lives on the thing it's about" shape this package
already uses (`ResolvedProduction` rolls up onto a Production id, not a new
entity).

## Interfaces

**CLI** (`forge production`):
- `forge production department-progress <book_id>` -- per-department
  counts/percentages plus a per-Scene status table.
- `forge production release-readiness <production_id>` -- the four gates
  and overall ready/not-ready.
- `forge production release <production_id> <version> --released-by <name>`
  -- the governed write.

**Backend** (`apps/studio/backend/app/routers/production_studio.py`):
- `GET /api/production-studio/books/{book_id}/department-progress` ->
  `BookDepartmentProgressResponse`
- `GET /api/production-studio/productions/{production_id}/release-readiness`
  -> `ReleaseReadinessResponse`
- `POST /api/production-studio/productions/{production_id}/release` (body:
  `{version, released_by}`) -> `ReleaseReadinessResponse`, or `404` if the
  Production/Book doesn't resolve, or `409` if a governed gate fails or the
  version repeats. Following the platform's `LookupError` -> 404 /
  `RuntimeError` -> 409 convention: `ProductionStudioReleaseError` is a new
  `RuntimeError` subclass distinct from
  `ProductionStudioProductionNotFoundError`. A successful release calls
  `graph_service.refresh()` per the platform's standing cache-invalidation
  contract (v4.39.1).

**Frontend** (`apps/studio/frontend/src/studios/ProductionStudio/`):
- `api/productionStudio.ts` -- `getBookDepartmentProgress()`,
  `getReleaseReadiness()`, `releaseProduction()`.
- `components/ProductionPipelinePanel.tsx` -- mounted as a new **Pipeline**
  tab in `ProductionStudio.tsx`, alongside (not replacing) the existing
  **Publish** tab. Renders per-department progress bars and a per-Scene
  status table (Production Pipeline card), plus the four release gates, a
  version/released-by form, and a Release button gated on all required
  gates passing (Release Ceremony card).

  The pre-existing "Publish" tab (v0.85/v0.86-era) is a *different,
  older* concept: "Ready to Publish" derived from `STAGE_ORDER`'s four
  stage states plus the Foundation-wide compiler's last recorded result.
  It was deliberately left untouched -- the new Pipeline tab does not
  collide with or replace it, since the two answer different questions
  (compiler-build readiness vs. Scene-native content + governed release
  readiness).

## Proof of concept

Verified against two real Books this release:

- **"Vector: Finding the Way Home"** (`NUM-BOOK-000005`, manuscript, 8
  Scenes): Story 8/8 (100%), Artwork 0/8 (not started), Voice 0/8 (not
  started) -- correctly resolved for the first time; previously reported
  0% Story under the old `resolve_book()`-only path.
- **"The Adventures of Detective Derivative"** (`NUM-BOOK-000001`,
  picture-book, 6 Scenes, fully produced): Story 6/6, Artwork 6/6, Voice
  6/6 -- 100% across all three departments.
- **`NUM-PROD-000001`** (rooted at Detective Derivative): all four release
  gates pass, `ready: true`. A scratch-copy write test (never touching the
  real `knowledge/` directory) succeeded once for version `2.0`, then
  correctly refused a duplicate `2.0` on a second attempt.

## Verification performed

- `ast.parse` on every new/changed Python file (compiler package + Studio
  backend models/service/router).
- `npx tsc -b --force` on `apps/studio/frontend` -- zero errors.
- Determinism: `resolve_book_department_progress()` and
  `evaluate_release_readiness()` run twice against the same real Canon
  snapshot produce byte-identical results.
- Validator sweep: `canon.production-pipeline.integrity` confirmed
  registered opt-in (`default_enabled=False`) in `build_default_registry()`;
  the real default `forge validate` profile is unaffected (zero
  `canon.production-pipeline.*` diagnostics leak into it); explicitly
  enabling it against real Canon produces zero findings (clean data).
- All write-path testing (`release_book()`) used disposable
  `cp -r knowledge /tmp/verify-knowledge*` scratch copies, confirmed clean
  via `git status --porcelain knowledge/productions/`, then deleted --
  the real, tracked `knowledge/` directory was never mutated by this
  release's own verification.

Not covered: true HTTP-level integration testing of the three new
endpoints (argument parsing/serialization/routing) -- the sandbox this
release was built in had no usable Python virtualenv or network access
for `pip install fastapi/typer/rich/pydantic`, so backend/CLI verification
was performed by importing the real business-logic modules directly and
calling them as plain Python (bypassing the framework's own
routing/CLI-parsing layer), against hand-rolled shims for the missing
packages. This proves the business logic is correct; it does not exercise
FastAPI's/Typer's own request-handling machinery.

## Declined, with reasons

- **Kanban board** -- a drag-and-drop board view over Scenes/departments
  duplicates the per-Scene status table this release already ships, for a
  purely presentational difference. Nothing in the PRD asked for
  drag-to-reorder or a board-specific interaction; the table already
  answers "what's the status of every Scene."
- **Global Production Explorer** -- a cross-Production search/filter page
  is a different, larger surface than "does this one Production's Book
  qualify for release." `Production Workspace` (v0.99.0) and the existing
  Dashboard already provide cross-Production visibility; adding a third
  overlapping surface risked exactly the "duplicated business logic /
  second standalone view" this codebase's own conventions warn against.
- **Production Analytics page** -- historical trend charts over release
  cadence, department velocity, etc. require persisted time-series data
  this release does not introduce (only a `release_history` list, not a
  metrics store). Scoped out as a follow-on once there's enough release
  history across real Productions to make a chart meaningful.
- **Mission Control notifications feed** -- a push/toast notification
  system for "your Book just became release-ready" is a cross-cutting
  platform concern (would need a durable notification store, read/unread
  state, possibly websockets) far beyond this release's Book-readiness
  scope.
- **Full multi-version Release Manager UI** -- a dedicated page for
  browsing/comparing every past release, diffing gate results across
  versions, etc. The `release_history` list already carries this data on
  the Production entity; a browsing UI for it is a legitimate future
  release once there's real multi-version history to browse, not before.
- **Formal Production Packages entity** -- see `release.py`'s own
  docstring: no separate `ProductionRelease`/`ReleaseManager` entity type.
  The `release`/`release_history` block on Production already mirrors this
  package's "roll-up lives on the thing it's about" convention; a new
  entity type would duplicate that state for no functional gain.
- **Per-scene Animation granularity** -- Animation stays Book/Reel-level
  only, not resolved per-Scene alongside Story/Artwork/Voice.
  `AnimationDirection` (v0.84.0) is inherently a Reel-level concept (camera
  moves, transitions across a sequence of Scenes), not a per-Scene
  authored field; forcing it into this module's three-department model
  would misrepresent what Animation actually is.
- **Lesson/Assessment departments** -- Lessons (`CompileLessonsStage`,
  v0.20.0) are a curriculum-compiler concept scoped to Concepts, not
  Scenes/Books; they have no natural per-Scene department slot in this
  release's Book-readiness model. Out of scope for a Book-shaped release
  ceremony.
- **Automatic AI "recommend next department"** -- the PRD's honest-data
  rule requires every AI proposal be labeled and human-accepted before a
  Canon write. A department-progress percentage is already the clearest,
  most honest signal for "what to work on next" a creator needs; adding an
  AI recommendation layer on top risks implying a judgment this release's
  purely deterministic rollup doesn't make.
