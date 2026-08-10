# Creative Story Studio (v8.0.0)

## What this is

The user delivered two specs back to back: a short, principles-only
"Numeria Creative Operating System" vision document (six Product
Invariants, a "Production Workspace" concept, no worked examples),
immediately followed by a much more concrete 37-section "Creative
Story Studio -- Requirements v1.0" -- Story Workspace, Character
Library reuse, Story/Scene/Artwork revision semantics, Art Studio,
publishing as a pointer/snapshot rather than a lock, a Republish flow,
immutable Publication Manifests with Publication History, a Creative
Status System, Smart Next Action, Creative Timeline, failure/
concurrency handling, a suggested data model, 9 required UI screens,
and 12 "Non-Negotiable Product Rules."

The second document is the real, implementable contract; the first
is the vision it sits inside. This release treats the concrete spec
as the one to build against, per this project's standing "research ->
scope to a shippable Core Release -> implement -> verify -> docs ->
commit/tag" convention -- large specs are never implemented wholesale,
a real feasible subset is chosen and the rest is explicitly declined
below, with reasoning.

**Version note:** the spec calls itself "v1.0." This project already
has an ancient v0.x/v1.x history (the Canon Expansion and Semantic
Layer era). Per this project's established version-collision
convention, the work ships as **v8.0.0** instead -- the next available
version number, disclosed here rather than silently overwritten.

## What the codebase already had (research finding)

Before writing any code, a dedicated research pass checked each of
the 12 Non-Negotiable Product Rules against the real codebase:

- **"Every generated image is a version"** -- already true.
  `ArtworkTake` entities already accumulate per-`SceneArtwork`, each
  with a `regenerated_from_take_id` lineage pointer (v0.67.0 onward).
- **"Published content can always be revised"** -- already true.
  `publish_take()` moves a `published_take` pointer; it has never
  deleted a prior take.
- **"Characters reusable across stories"** -- already true. Character
  Canon entities are referenced by id from any Scene/Story; nothing
  copies a Character per-Book.
- **"Every artwork version knows which Scene Revision produced it"**
  -- the one genuine gap. `generate_scene_take()` stamped rich
  provenance (prompt/style/composition/appearance versions, character
  references) onto every `ArtworkTake`, but never recorded *which
  version of the Scene's own content* it was generated from, because
  no such version counter existed on `Scene` at all.

This gap -- Scene content changing invisibly out from under already-
published artwork, with no way to tell -- is the concrete, scoped
target of this release.

## What shipped

### 1. `Scene.content_revision` -- a monotonic counter, not a history

`scene_context_service.apply()` (the real backend endpoint every
Scene content edit in Story Architect goes through --
`draft`/`learning.*`/`atmosphere`/`location`) now bumps a
`content_revision` integer on every successful write, immediately
before it rewrites `entity.yaml`.

Following this project's established "absent means the baseline"
convention (the same one `version: 1.0.0` already uses on every Canon
entity), a Scene with no `content_revision` field yet is implicitly
revision 1 -- no backfill migration was needed across the 18 existing
authored Scenes.

This is deliberately a **bare counter**, not a stored history of past
content bodies. Recovering *what* an old revision actually said is
out of scope for this release (see Declined, below). What it unlocks
is comparability: a later reader can always tell whether a Scene has
changed *since* some earlier point, without knowing what changed.

### 2. `ArtworkTake.generation.source_scene_revision`

`numeria_forge.artwork.pipeline.generate_scene_take()` now stamps the
Scene's current `content_revision` onto every new take's `generation`
provenance dict, alongside the prompt/style/composition/appearance
versions it already recorded. This is the missing half of Rule #4:
every artwork version now knows exactly which Scene revision it was
generated from.

### 3. Artwork staleness detection

`numeria_forge.production.scene_pipeline.resolve_scene_production()`
now compares, for every Scene with a published `SceneArtwork` take,
the take's recorded `source_scene_revision` against the Scene's
*current* `content_revision`. If the Scene moved on since the
published take was generated, `SceneProductionStatus.artwork_stale`
is `True` and a `production.scene-artwork-stale` warning diagnostic
is appended, naming both revisions.

This deliberately **never downgrades** `artwork` out of
`StageState.READY` -- staleness is a second, independent signal a
caller renders alongside the existing stage badge, not a new failure
mode that blocks anything.

### 4. Publication History -- `release_history` on `ReleaseReadiness`

`numeria_forge.production.release.ReleaseReadiness` (the v5.0.0
Release Ceremony's readiness snapshot) now carries a `release_history`
tuple: every past `release_record` already written to the Production
entity's own `release_history` list, oldest first, read straight off
the entity -- never recomputed, purely informational. `release_book()`
(the governed write) is unchanged in its gating logic.

### 5. Per-release reproducibility snapshot

`release_book()`'s `release_record` now carries a `scenes` list: for
every Scene in the released Book, its `content_revision` at the
moment of release and which `ArtworkTake` (if any) was the published
one. This is a **reference snapshot, not a content snapshot** -- it
answers "what Scene revision and what Take were live for release X"
precisely, without duplicating the Scene's prose or the artwork's
image bytes into every release record. It's built with one extra call
to `resolve_book_department_progress()` (already imported), no new
resolution logic.

### 6. Studio surfacing

- Backend: `ReleaseReadinessResponse` (Pydantic) and
  `_release_readiness_response()` now carry `release_history` through
  to the Studio API; `SceneProductionStatusModel`/
  `_department_progress_response()` already carried `artwork_stale`
  from the numeria_forge layer through unchanged.
- Frontend (`api/productionStudio.ts`): `ReleaseHistoryEntry` and
  `SceneProductionStatus.artwork_stale` / `ReleaseReadiness.
  release_history` types added.
- Frontend (`ProductionPipelinePanel.tsx`, the real "Production
  Pipeline" + "Release Ceremony" UI): a "Scene changed" flag next to
  the Artwork badge on any stale scene row (tooltip carries the real
  diagnostic message), and a "Publication History" list on the
  Release Ceremony card reading `release_history` newest-first
  (version, date, released by, scene count pinned).

## A real bug found and fixed during verification

Real-data verification (below) surfaced a `NameError: name 'book_id'
is not defined` in `release_book()`'s new reproducibility-snapshot
code -- it referenced a local `book_id` that this function never
actually assigned (`_book_id_for_production()` computes it, but in a
*different* function's scope). Fixed by reusing the already-computed
`readiness.book_id` from the `evaluate_release_readiness()` call this
function already makes, rather than re-deriving it. Re-ran the same
real-data release against Detective Derivative after the fix; it
produced a correct 6-scene snapshot with the right `published_take_id`
for every scene.

## Verification

- `npx tsc -b --force` (full Studio frontend build): clean, zero
  errors.
- Real-data trace against `NUM-PROD-000002` (Vector, Book V): resolved
  its 8 real Scenes and 4 real release gates correctly; `ready: true`,
  `release_history: []` (never released).
- Real-data trace against `NUM-BOOK-000001` (Detective Derivative):
  confirmed all 6 scenes resolve `artwork_stale: False` on unmodified
  Canon data.
- Live staleness proof: bumped `NUM-SCN-000001`'s `content_revision`
  to 2 (simulating a real content edit) against a disposable copy of
  the repo, re-resolved, and confirmed `artwork_stale` flipped to
  `True` with diagnostic *"Scene 'NUM-SCN-000001' changed (content
  revision 2) since its published artwork 'NUM-ARTTAKE-000068' was
  generated (revision 1) -- consider generating a new take."* --
  while `artwork` itself stayed `READY`, confirming the "never
  downgrades" contract.
- Live release proof: ran `release_book()` against
  `NUM-PROD-000001` (Detective Derivative) in a disposable repo copy,
  confirmed (after the bugfix above) a correctly-populated
  `release_history` entry with a 6-scene snapshot, each entry carrying
  the right `content_revision` and `published_take_id`.
- All disposable-copy verification runs never touched the real
  `knowledge/` data in this repository.

## Declined (out of scope for this Core Release)

The 37-section spec asks for considerably more than the above. What's
declined, and why:

- **Full content-snapshot recovery** ("what did an old revision
  actually say"). `content_revision` is a bare counter by design;
  storing every past Scene body would be a real, separate content-
  versioning feature (storage format, diffing, retention policy) --
  not a natural extension of the staleness-detection gap this release
  closes.
- **Story-level revision** (as distinct from per-Scene). The spec's
  worked examples are all Scene-granular; no existing resolver treats
  a Book/Story as a single versioned unit, and inventing one wasn't
  needed to satisfy Rule #4.
- **Concurrency / conflict detection** (two editors on the same
  Scene). No multi-user editing session infrastructure exists in this
  Studio at all yet; this is real, separate feature work.
- **"Generation Job" terminology rename** and the spec's suggested
  REST endpoint shapes (`POST /scenes/{id}/versions`, etc.). This
  project's real endpoints (`scene_context_service.apply()`,
  `artwork_authoring` router, `production_studio` router) are
  functionally equivalent and already shipped; renaming working,
  tested API surface for naming-convention parity with a spec's
  suggested sketch is churn with no functional benefit.
- **Immutable "Publication Manifest" as a dedicated new entity type.**
  The spec's own described behavior -- an immutable per-release
  record, readable in a Publication History list -- is exactly what
  `release_history` already is (a governed, append-only list on the
  Production entity). A parallel `PublicationManifest` entity type
  would duplicate this without adding capability.
- **Smart Next Action / Creative Timeline / Creative Status System**
  as new dedicated subsystems. Materially the same ground is already
  covered by shipped machinery from earlier releases -- the Producer
  Decision Engine (v7.15.0), Truth Engine (v7.7.0), Producer
  Conversation (v7.8.0), and `WhatsNextCard`/workflow engine
  (v4.28.0-v4.29.0). Rebuilding parallel systems under new names was
  not in scope.
- **Full rebuild of all 9 required UI screens.** Most already exist
  under different names built across 40+ prior releases (Story
  Architect Workspace, Art Department/Artwork Studio, Book Studio,
  Production Center). This release extends the one real UI surface
  the gap actually touches (`ProductionPipelinePanel.tsx`) rather than
  rebuilding working screens to match the spec's suggested screen
  inventory.
- **"Update Artwork" navigation CTA** on a stale scene row.
  `ProductionPipelinePanel.tsx` has no router/navigate prop reaching
  it today -- wiring a new cross-Studio navigation channel just for
  this one CTA was out of scope. The staleness signal itself (badge +
  tooltip carrying the real diagnostic) ships; only the one-click jump
  to the Art Department for that Scene is deferred.
