# Governed Production Handlers (v0.89.0)

## What this is

v0.88.0 proved the claim -> revalidate -> run lifecycle was sound
using one deterministic placeholder for every action. This release
wires the first *real* handlers in behind that exact call site --
`numeria_forge.production.handlers` -- so a job can now genuinely
execute an already-governed pipeline instead of always "succeeding"
with a synthetic message. v0.88.0 answered "how does Numeria reliably
claim and process approved work?" This release answers "can Numeria
execute one real production action through the queue using the same
governed pipeline already used by CLI and Studio?" -- yes.

## Which actions got a real handler, and why the mapping differs from the brief

The brief's own illustrative action names -- `animation.generate`,
`animation.review`, `animation.publish` -- don't exist as action ids
anywhere in the codebase. `planner.ACTION_CATALOG` (v0.86.0's real,
fixed catalog) is `resolve_story` / `resolve_artwork` /
`run_voice_workflow` / `attach_animation_direction` /
`resolve_animation_errors` / `review_animation` / `export_reel` /
`mark_production_ready`, plus the dynamic `resolve_warning:<code>`
family. Inventing new action ids the planner doesn't recommend and the
registry doesn't register would have meant either duplicating planner
rules inside this new module, or shipping handlers permanently
unreachable through the real job-creation path (`create_job()` only
accepts an `action_id` already in `plan_production()`'s own
`available_actions`).

Instead, this release wires real handlers onto the two *existing*
actions that map cleanly onto an already-governed, parameter-light
pipeline, with no execution-specific shortcuts required:

| action_id | Real handler calls | Produces |
|---|---|---|
| `review_animation` | `animation.resolve_animation()` (v0.84.0) | A readiness report (no Canon write, no artifact) |
| `export_reel` | `resolve_animation()` then `reel.export.export_reel_mp4()` (v0.76.0/v0.77.0) | A real MP4 at `<compiled_root>/<reel_id>/animations/<direction_id>.mp4` |

Both are the *identical* call sequences `forge animation
preview`/`forge animation export` already run -- the handler is a thin
wrapper that reads the Production's `animation_direction` pointer and
calls the same functions, nothing new.

### What stays on the placeholder, and why

- `attach_animation_direction`, `resolve_story`, `resolve_artwork`,
  `run_voice_workflow`, `resolve_animation_errors` all require
  open-ended *creative authoring input* (a camera plan, which specific
  fix to apply, what an artist should draw) that no headless worker
  can synthesize without inventing content on the Production's behalf.
  Wiring any of these today would mean guessing -- exactly the
  "execution-specific shortcut" the brief's own scoping guidance warns
  against.
- `artwork.generate`/`voice.generate` (the brief's own "potentially
  add" list) were investigated and deliberately deferred.
  `artwork.pipeline.generate_take()` and `voice.pipeline.
  generate_take()` both require a specific `artwork_id`/`voice_line_id`
  target -- one Character's one Artwork slot, one Scene's one
  VoiceLine -- and no such id exists anywhere on `ProductionJob` or in
  the Production-level `resolve_artwork`/`run_voice_workflow` actions,
  which are stage-level remediations, not single-entity actions.
  Wiring either up today would mean guessing which slot to regenerate
  (an execution-specific shortcut) or extending `ProductionJob`'s own
  schema with arbitrary per-action parameters (a real schema change,
  out of this release's scope). Both remain real candidates for a
  future release once a job can carry a target entity id.
- `mark_production_ready` has no underlying write operation to call at
  all -- there is no mutable "ready" field on the `Production` entity
  anywhere in the Canon schema; `resolved.overall_ready` is entirely
  derived from the four stages. A handler for it would mean designing
  new Canon schema, not "reuse an existing governed pipeline."

## The handler contract

`numeria_forge.production.handlers`:

```
ActionHandler = Callable[[ProductionJob, HandlerContext], HandlerResult]
```

- `HandlerContext(query, compiled_root, music_root)` -- exactly the
  inputs `revalidate_and_run()` already has in hand the instant it's
  about to run a job. A handler never re-loads the Canon or
  re-resolves the Production itself; `query` is the identical fresh
  `KnowledgeQuery` the worker built this instant, never a stale one.
- A handler calls exactly one existing domain pipeline function --
  never invents new business logic, never re-implements what
  `resolve_animation()`/`export_reel_mp4()` already does.
- `HandlerResult(outcome, message, changed_entity_ids, created_entity_ids,
  artifact_paths)` -- `outcome` is a closed two-value vocabulary
  (`"succeeded"`/`"failed"` only). A handler that can't complete raises
  `ProductionActionHandlerError` instead of returning `"failed"`, so
  the result type only ever describes a completed execution.
- No handler ever decides `available`/`blocked`/`superseded` -- that's
  decided once, by `plan_production()`, before a handler is even
  looked up. This is "never duplicate planner rules inside the
  handler," structurally enforced: a handler literally cannot see the
  plan, only the one job it was asked to run.

`worker.revalidate_and_run()` now looks up `get_handler(job.action_id)`
immediately before running: if one is registered, it runs and its
`HandlerResult` becomes the attempt's `result` (with `"placeholder":
false`); otherwise the v0.88.0 placeholder still runs unchanged
(`"placeholder": true`). A `ProductionActionHandlerError` -- from a
handler, or from a handler returning `outcome="failed"` -- is caught
the same way the placeholder's own (still unreachable) exception path
already was: the job becomes `FAILED` with
`ErrorCode.EXECUTION_ERROR`.

## Normalized result shape

`ProductionJobAttempt.result` (established in v0.88.0) now has two
possible shapes:

```
# v0.88.0 placeholder (every other action_id)
{"placeholder": true, "outcome": "succeeded", "message": "..."}

# v0.89.0 real handler (review_animation, export_reel)
{"placeholder": false, "outcome": "succeeded", "message": "...",
 "changed_entity_ids": [...], "created_entity_ids": [...],
 "artifact_paths": [...]}
```

`placeholder: false` is the caller's signal that real work actually
happened. Neither of this release's two handlers writes to Canon
(`export_reel_mp4()` is a pure function of its manifest/assets/config
arguments; `resolve_animation()` is read-only), so `changed_entity_ids`
and `created_entity_ids` are empty for both today -- they exist for a
future handler that *does* create a Canon entity (an `ArtworkTake`, a
`VoiceTake`) to populate. `export_reel`'s `artifact_paths` carries the
one real, on-disk proof: the MP4's path.

## A note on "does the plan change afterward"

The brief's own worked example expects the plan to change after a
successful handler run (an immutable take created, the next
recommended action shifting). For this release's two chosen actions,
it doesn't, and that's the honest, verified result: `export_reel`
produces an artifact but writes nothing to Canon, and
`resolve_production()`'s animation-stage resolution has no notion of
"has this direction already been exported" -- only whether an
`AnimationDirection` is attached and ready. Running `export_reel`
through the queue against the real `NUM-PROD-000001` left
`plan_production()`'s output byte-for-byte identical before and after
(same `current_stage`, same `completion_percent`, same three available
actions). This is a property of *which* two actions got a real handler
this release, not a gap in the revalidation machinery -- a future
handler that creates an `ArtworkTake`/`VoiceTake`/attaches a new
`AnimationDirection` genuinely would move the plan, and
`revalidate_and_run()` already re-resolves and re-plans fresh on every
single job, so it would already see that shift correctly next time.

## CLI and backend

`forge production job`/`jobs` (`commands/production.py`) already
printed each attempt's `outcome`/`message`; `_print_attempts()` now
also prints `Created:`/`Changed:`/`Artifact:` lines whenever a real
handler's result populates them -- absent entirely for placeholder
attempts, exactly mirroring the result dict's own optional fields.

Backend: no new endpoints, no `ProductionJobResponse` schema change --
`ProductionJobAttemptResponse.result` was already a plain `dict` field
(v0.88.0), so the richer v0.89.0 shape flows through
`production_jobs_service.py`'s existing `_to_attempt_response()`
untouched. The model's own docstring was updated to document both
shapes.

## Verification

- **`ast.parse`**: every new/edited Python file (`production/
  handlers.py`, `production/worker.py`, `production/__init__.py`,
  `commands/production.py`, and the backend `production_jobs` model)
  parses cleanly. `typer`/`fastapi`/`pydantic` remain uninstallable in
  this sandbox -- the established ceiling for CLI/backend files.
- **`npx tsc -b`**: zero errors across `apps/studio/frontend` (no
  frontend files touched this release).
- **Full Canon validator sweep**: 22 validators, **0 errors**, 65
  warnings -- identical to the v0.85-88.0 baseline, exactly as
  expected: neither real handler writes to Canon.
- **`review_animation`, real data**: queued and processed against the
  real `NUM-PROD-000001` (Detective Derivative) -- `succeeded`, attempt
  result `placeholder: false`, message *"Reviewed
  'NUM-ANIMDIR-000001' -- ready, 5 readiness diagnostic(s) (0 error, 1
  warning)"*, matching `forge animation preview`'s own findings for
  the same direction exactly.
- **`export_reel`, real data**: queued and processed against the same
  Production -- `succeeded`, a genuine MP4 written to
  `build/reels/NUM-REEL-000001/animations/NUM-ANIMDIR-000001.mp4`,
  confirmed on disk (4,238,504 bytes) and via `ffprobe`
  (duration 104.534s, matching the handler's own reported 104.5s).
- **Handler error path**: called `_review_animation_handler()`
  directly against a nonexistent Production, confirmed it raises
  `ProductionActionHandlerError` rather than crashing or silently
  succeeding.
- **Full real flow, end to end** (the brief's own acceptance test,
  adapted to the two real action ids this release ships):
  `plan_production()` exposed `export_reel` as available ->
  `create_job()` created an approved job -> `process_one()` claimed,
  revalidated, and ran the registered `export_reel` handler ->
  `succeeded`, with a real, verified MP4 artifact ->
  `plan_production()` re-run afterward, confirmed identical to before
  (documented above as the honest, correct result for this
  non-Canon-writing action).
- All `var/production-jobs/` test data and every MP4 produced during
  verification were deleted afterward; the repository's tracked
  content is unchanged by this release except the Python files listed
  above.
