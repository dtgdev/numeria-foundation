# Production Foundation (v0.85.0)

## What this is

A new Canon entity, `Production`, and a new top-level Studio that rolls
up four already-governed pipelines -- Book Composition (v0.70.0, Story
+ Artwork), Voice Generation / Narrated Reel (v0.64.0/v0.73.0, Voice),
and Animation Studio (v0.84.0, Animation) -- into one status board and
a deterministic Timeline. A `Production` is the object a creator
actually thinks in terms of ("I'm making Book 1"): it references an
approved Book, and optionally a Reel and an AnimationDirection, and
asks each of those four pipelines what state it's already in.

The spec this release was built from put it precisely: "This release
should not generate anything new. It should orchestrate what already
exists." A `Production` owns nothing -- it references already-governed
Canon entities, the same "reference, don't own" convention `Reel`
(v0.75.0) established for `Book` and `AnimationDirection` (v0.84.0)
established for `Reel`. Deleting a `Production` loses no Canon fact
about the story -- only a way of tracking its progress.

## Is / isn't

**Is:** a governed, resolvable `Production` entity rooted at a Book,
with a Dashboard (per-stage readiness + an overall percentage) and a
Timeline (the fixed Story -> Artwork -> Voice -> Animation dependency
order), both computed live by re-asking the pipeline that already owns
each answer. Read-only with respect to the Canon it inspects -- the
only writes this release performs are creating the `Production` entity
itself and its `HAS_PRODUCTION` edge.

**Isn't**, per the spec's own explicit "what deliberately stays out"
list, carried through unchanged into this implementation: an AI
Producer, autonomous planning, a job queue, background workers, cost
accounting, a marketplace, YouTube/TikTok export. Those are named in
the spec as later, separately-dated releases (v0.86.0 Producer Engine
through v0.90.0 Commerce) -- not omissions from this one.

## The rollup boundary: three resolvers, never re-derived

```
Canon (Production -> Book, optionally -> Reel/AnimationDirection)
      |
      v
resolve_production()  -- numeria_forge.production.resolver
      |
      +--> resolve_book()          -- numeria_forge.books.resolver   (Story, Artwork)
      +--> narration VoiceLine/VoiceTake check  -- mirrors BookNarrationVoiceValidator (Voice)
      +--> resolve_animation()     -- numeria_forge.animation        (Animation)
      |
      v
ResolvedProduction
  (four ProductionStage entries, graph_diagnostics, overall_ready, overall_percent)
```

`resolve_production()` never re-implements a readiness check another
pipeline already owns -- it calls `resolve_book()` for Story and
Artwork, mirrors `BookNarrationVoiceValidator`'s own narration ->
`VoiceLine` -> published `VoiceTake` check for Voice, and calls
`resolve_animation()` directly for Animation (only if the `Production`
carries an `animation_direction` pointer -- otherwise Animation is
`not_started`, since there's nothing yet to resolve). This is the same
"orchestrate what already exists, never re-derive" boundary rule
`ANIMATION_STUDIO.md`/`REEL_EXPORT_PIPELINE.md` already established one
layer down: here, Production never re-resolves the Book or Reel graphs
itself, it only asks the pipeline that already owns each answer.

`resolve_production(production_id, *, query, compiled_root, music_root=None)`
(`numeria_forge/production/resolver.py`):

1. Resolves the `Production` entity and its required `book` pointer.
2. Calls `resolve_book()`; buckets its diagnostics into Story vs.
   Artwork by a literal `_ARTWORK_CODES` frozenset (not a prefix
   check), so an unknown future `resolve_book()` code defaults to the
   Story bucket rather than silently vanishing from both.
3. Re-derives the narration-purposed `VoiceLine` -> published
   `VoiceTake` check for the same pages `resolve_book()` already
   resolved, for Voice.
4. If the `Production` carries an `animation_direction` pointer, calls
   `resolve_animation()` for Animation; otherwise the stage is
   `not_started`.
5. Rolls all four `ProductionStage` entries into one
   `ResolvedProduction`.

## `StageState`: a deliberately coarser three-state model

`StageState` is `not_started` / `in_progress` / `ready` -- coarser on
purpose than any one pipeline's own richer vocabulary (draft/approved/
rejected/published, etc.). Each stage's own diagnostics are preserved
verbatim in its `diagnostics` tuple; `StageState` is only the
one-glyph roll-up a Dashboard renders.

| Stage | Source | `ready` when |
|---|---|---|
| Story | `resolve_book()` (non-artwork diagnostics) | no ERROR-severity diagnostic |
| Artwork | `resolve_book()` (artwork-coded diagnostics) | at least one page's artwork resolved and no ERROR-severity diagnostic |
| Voice | narration `VoiceLine` -> published `VoiceTake` check | every narrated page's narration has a published take |
| Animation | `resolve_animation()` (only if `animation_direction` is set) | `resolve_animation()` reports `ready = True` |

`STAGE_ORDER = ("story", "artwork", "voice", "animation")` is a
literal fixed tuple, not a graph/topological-sort solver -- deliberate,
per the spec's own "simply visualize dependency order... deterministic.
No AI planning required." This release only ever has these four
stages in this fixed order; a future release could *extend* this
tuple (Music, Captions, Publishing are named in the long-term roadmap)
but nothing here forecloses that -- it isn't a general-purpose planner
this release chose not to build, it's a fixed order this release
explicitly scoped to (see "Existing Pipelines Only": "The Production
should call: Story, Artwork, Voice, Animation. Nothing else.").

`overall_ready` is `True` iff there is no ERROR-severity
`graph_diagnostics` entry and every stage is `ready`.
`overall_percent` is `round(100 * ready_stage_count / len(stages))` --
deliberately coarse, whole-stage weighting rather than per-page or
per-frame, matching the spec's own worked "78%" example.

## Canon registration

- `Production` -- prefix `NUM-PROD`, required fields `id, name, type,
  status, version, slug, book` (`domain/canon/prefixes.py`).
- `HAS_PRODUCTION` -- `Book -> Production`, category `publishing`
  (`knowledge/ontology/relationship-types.yaml`). Deliberately does
  **not** enforce "one Production per Book" -- the same permissive
  "several derived things over one source" convention `HAS_REEL` and
  `HAS_ANIMATION_DIRECTION` already established. Multiple Productions
  against the same Book (a re-edit, a different episode cut) is an
  intended use case, not an accident to guard against.
- A `Production` carries `book: {id: ...}` (required) plus optional
  `reel: {id: ...}` and `animation_direction: {id: ...}` pointers --
  the same dual-modeled "pointer field + formal relationship edge"
  convention `Reel`/`AnimationDirection` already established.

## CLI

`forge production create|status` (`numeria_forge/commands/production.py`):

- `create BOOK_ID [--name]` -- authors a new `Production` entity plus
  its `HAS_PRODUCTION` edge, reusing the exact same
  `numeria_forge.commands._workspace_shared` helpers (`next_entity_id`,
  `next_relationship_id`, `slugify`, `write_entity`) every other
  `forge <domain> create` command already calls. Never rejects a
  second Production against the same Book.
- `status PRODUCTION_ID [--reels-root] [--music-root] [--json]` --
  calls `resolve_production()` and prints each stage's state plus its
  underlying diagnostics, then the overall percent/ready line.
  Read-only -- generates nothing, compiles nothing.

## Backend and frontend

`apps/studio/backend/app/{models,services,routers}/production_studio.py`
expose exactly two actions: `POST /api/production-studio/books/{book_id}/productions`
(create) and `GET /api/production-studio/productions/{production_id}/status`
(resolve). No GET endpoint for a Production's own authored fields --
already visible client-side through the same Canon entity graph
`useStudio()` loads once for the whole app, the same "no new read
endpoint, the graph already has it" convention `BookStudio`/
`AnimationStudio` established.

`apps/studio/frontend/src/studios/ProductionStudio/` adds Production as
a new top-level nav section: a Book selector, a Productions list with
a create flow, and -- once a Production is selected -- a Dashboard
card (name, refresh, graph diagnostics, per-stage badges, an overall
progress bar + ready/not-ready label) and a Timeline card (an ordered
list of the four stages with arrows and per-stage diagnostics).

## Verification

- **Canon load + cross-reference**: `CanonLoader().load()` loads the
  real `NUM-PROD-000001` entity without error; its id prefix and
  required fields match the registration above; the
  `HAS_PRODUCTION` relationship type is registered under
  `knowledge/ontology/relationship-types.yaml`'s `relationship_types:`
  key.
- **Full validator sweep**: the real `create_default_canon_validators()`
  pipeline (all 22 default-enabled Canon validators, run via
  `ValidationContext`) against the whole Canon including the new
  entity and relationship: **0 errors**, 65 warnings -- identical
  counts to the pre-v0.85.0 baseline, confirming no regression.
- **`ast.parse`**: every new/edited Python file (`prefixes.py`,
  `production/models.py`, `production/resolver.py`,
  `production/__init__.py`, `commands/production.py`, `cli.py`, and
  the backend `production_studio` module) parses cleanly. `typer`/
  `fastapi`/`pydantic` remain uninstallable in this sandbox (no
  network access), so this is the established verification ceiling
  for CLI/backend files in this codebase, same as every prior release.
- **`npx tsc -b`**: zero errors across the full `apps/studio/frontend`
  project.
- **Real pipeline, against real Detective Derivative data**: created
  `NUM-PROD-000001` rooted at `NUM-BOOK-000001`, then ran
  `resolve_production()` against it. With only `book` set, Story/
  Artwork/Voice resolved `ready` and Animation correctly resolved
  `not_started` (no `animation_direction` pointer yet) -- 75% overall,
  not ready. After adding the `animation_direction` pointer to the
  real, richly-authored `NUM-ANIMDIR-000001` (the same direction that
  produced v0.84.0's exported MP4), all four stages resolved `ready`:
  **100% overall, ready**, with a real `animation.missing-music`
  warning correctly surfaced from `resolve_animation()` -- proving the
  rollup calls into a real pipeline's real diagnostics rather than a
  stub.

## What deliberately stays out

Per the spec's own list, verbatim: an AI Producer, autonomous
planning, a queue, workers, background jobs, cost accounting, a
marketplace, YouTube export, TikTok export. Each is named in the
reshaped roadmap as a later, separately-dated release (v0.86.0 Producer
Engine, v0.87.0 Production Queue, v0.88.0 Publishing Foundation,
v0.89.0 Creator Marketplace Foundation, v0.90.0 Commerce) -- not an
omission from this one. Nothing in this release's schema forecloses
any of them: `Production` is a plain entity with pointer fields, not a
closed state machine.
