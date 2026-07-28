# Parameterized Production Actions (v0.92.0)

## What this is

v0.85-91.0 built a complete Production system -- status rollup,
deterministic planning, a durable job queue, a claiming worker, and
two real governed handlers (`review_animation`, `export_reel`) -- but
every action in it names a *stage*, never an *entity*. "Run the voice
workflow" and "resolve the artwork stage" are navigational hints
pointing a human at manual work; nothing in the job schema could say
"generate a take for *this exact* Artwork" or "*this exact* VoiceLine."
This release adds that: `artwork.generate` and `voice.generate`, two
new parameterized action types that name a specific target entity,
validated before a job is ever queued and re-validated fresh before
it ever runs.

Per the spec's own explicit constraint, this is execution-only:
**`planner.py`, `ACTION_CATALOG`, and `build_plan()` are byte-for-byte
unchanged.** Confirmed by re-reading the diff, not just by intent.

## The parallel admission path

`planner.ACTION_CATALOG` is a fixed tuple of eight stage-level action
ids plus the dynamic `resolve_warning:<code>` family --
`artwork.generate`/`voice.generate` were never going to fit inside it
without either extending the planner (forbidden by the spec) or
duplicating planner rules inside `jobs.py` (which the v0.89.0 handler
docstring already calls out as the wrong move). `jobs.create_job()`
has always gated a classic action on membership in the *fresh plan's*
`available_actions`; a parameterized action type can never appear
there, because the planner was never taught about it and this release
doesn't teach it.

So parameterized actions get a second, narrower admission gate
instead of a plan-membership check: `production.parameters.
validate_parameters()`, which answers "does this exact target entity
exist, belong to this Production's own Book, and remain eligible" --
never "is this action in the current plan." `jobs.create_job()` and
`worker.revalidate_and_run()` both branch on `is_parameterized_
action_type(action_id)` right at the top, before either function's
classic v0.87/v0.88 logic runs at all. The classic path -- everything
`review_animation`/`export_reel`/`resolve_story`/etc. already do -- is
untouched: same idempotency-first / registered / resolvable /
not-blocked / available / approval-recorded sequence, byte-for-byte.

## What "belongs to this Production" means

Neither `Artwork` nor `VoiceLine` carries a direct Book/Production
pointer -- `Artwork` only points at a `Character`; `VoiceLine` points
at a `Character` and, for narration lines, a `Narration`. This release
reuses the same `books.resolver.resolve_book()` traversal `resolve_
production()` itself already depends on, to answer "which Characters
and Narrations does this Production's Book actually reference":

    resolve_book(book_id, query).pages
        -> page.scene.get("participants")   # Character ids in-cast
        -> page.narration.id                # Narration ids in-book

An `Artwork` is eligible iff its `character.id` is one of those cast
Character ids. A `VoiceLine` is eligible iff its own `narration.id` is
one of the Book's narration ids, or (covering non-narration signature
lines) its `character.id` is one of the cast Character ids. Both
checks are pure reads -- no new Canon schema, no new relationship
type, and verified against real Detective Derivative data (see
Verification below): 5 eligible Artworks, 8 eligible VoiceLines out of
24 and a larger VoiceLine population respectively, correctly excluding
entities belonging to other characters/books.

The spec's own validation checklist also lists "belongs to Workspace"
as a separate check from "belongs to Production." This repository's
Workspace/Project model (v0.78-83.0) has never been extended to a
per-entity ownership tag on `Artwork`/`VoiceLine`, and every entity in
this Canon lives under the same single default Workspace today --
there is no data for a second check to examine. This release folds
"belongs to Workspace" into "belongs to Production" and documents that
honestly rather than adding an always-true check that would be theater
instead of governance. A genuinely multi-tenant Foundation would need
Workspace scoping added to `Artwork`/`VoiceLine` themselves before this
distinction could mean anything real.

## Approval bound to action + parameters

`_find_duplicate()` in `jobs.py` now compares `parameters` alongside
`(production_id, action_id, idempotency_key)`. Reusing an idempotency
key with the *same* validated target replays the original job
(standard idempotent-POST semantics). Reusing it with a *different*
target raises `IDEMPOTENCY_KEY_PARAMETER_MISMATCH` instead of silently
returning the stale job or silently creating a second one under the
same key -- this is the concrete implementation of the spec's "changing
artworkId invalidates approval" requirement. Verified directly: the
same key against a different `artwork_id` raises the mismatch error;
against the same `artwork_id` it returns the original job unchanged.

## Revalidation, structurally different from the classic path

`worker.revalidate_and_run()` branches on `is_parameterized_action_
type()`: a classic job still gets the v0.88.0 blocked/available plan-
membership check; a parameterized job skips that check entirely (it
would always incorrectly mark it superseded, since parameterized
actions were never plan members) and instead re-runs `validate_
parameters()` fresh against the current Canon. A target that became
ineligible since the job was queued -- verified directly by tampering
a persisted job's target to an entity outside the Production's Book
and re-running the worker -- moves the job to `SUPERSEDED` with the
validation failure as the message, never to `RUNNING`.

## Typed execution contexts, not `dict[str, Any]`

Per the spec's explicit ask, `handlers.py` adds `ArtworkGenerationContext`
and `VoiceGenerationContext` -- built from `job.parameters` at the top
of each handler, so a malformed job record fails loudly (a wrapped
`ProductionActionHandlerError`) at construction time rather than a
silent `None` read three lines into handler logic. Each handler calls
exactly one existing governed pipeline function --
`artwork.pipeline.generate_take()` / `voice.pipeline.generate_take()`,
the same functions `forge artwork generate`/`forge voice generate`
already call -- using each pipeline's own offline default provider
(`DeterministicRenderProvider` for artwork, its only provider;
`LocalToneSynthesizerProvider` for voice, the same fallback the CLI
itself uses without `--provider`). A headless worker never exposes a
provider choice; that's a deliberate scope decision, not an oversight.

`generate_take()` always creates a brand-new Take with `approval_
status: "draft"`/`published: False` -- immutable take history is
satisfied by construction, and because generation was never a
Canon-approving operation, `resolve_production()`/`plan_production()`'s
output is provably unaffected by a parameterized job succeeding.
Verified directly: `plan_production()`'s `current_stage`, `completion_
percent`, and `recommended_actions` were captured before and after a
real `voice.generate` run and found identical.

## CLI, backend, and Studio wiring

- `forge production execute` gains a repeatable `--param name=value`
  flag, parsed into the `parameters` dict `create_job()` now accepts.
- `forge production worker run` now actually threads its own
  `knowledge_root` (resolved from `--path` but never passed to `run_
  worker_loop()` before this release -- a confirmed pre-existing gap)
  into the worker, which the two new handlers require to call
  `generate_take()` against real Canon.
- Backend: `ProductionJobCreateRequest`/`ProductionJobResponse` gain
  `parameters`; a new `GET /api/productions/{id}/parameterized-actions/
  {action_type}/targets` endpoint lists every currently-eligible
  target for the Studio's own picker, wrapping `list_eligible_
  targets()`. New `ErrorCode` members map to 400/404/409 following the
  same "malformed request / not found / state conflict" convention the
  existing error map already uses.
- Frontend: `api/productionJobs.ts` gains `parameters` on `ProductionJob`,
  an optional `parameters` on `CreateProductionJobInput`, and
  `listParameterizedActionTargets()`. `ProductionStudio.tsx`'s Planning
  card gains a second, separate mini-section -- action-type dropdown,
  target dropdown (populated live from the new endpoint), "Approve and
  Queue" -- deliberately never merged into the existing planner-driven
  recommendation, since a parameterized action is never
  plan-recommended by this release's own design. "The UI remains
  deterministic. The planner recommends the action. The producer
  chooses the target," per the spec's own framing.

## What stays out

- **`animation.generate`, `artwork.regenerate`, `voice.regenerate`,
  `publish.take`** -- the spec's own longer illustrative list. Only
  `artwork.generate`/`voice.generate` have both a stable, parameter-
  light governed pipeline and a clear single entity_type target;
  `regenerate`/`publish` would need their own eligibility rules
  (an existing Take, not a fresh entity) this release didn't design.
  Adding an action type is a `register_parameterized_action()` call
  away for a future release -- the registry was built to support that
  without touching `jobs.py`/`worker.py` again.
- **v0.93.0 "AI Producer (Advisory Mode)"** -- explicitly out of scope
  for this release; this release's job is only to make the target
  parameter *governable*, not to decide it automatically.

## Verification

- **Real runtime execution, not just `ast.parse`**: `numeria_forge.
  production` has no `typer`/`fastapi`/`pydantic` dependency, so this
  release's Python domain code (`parameters.py`, `jobs.py`, `worker.py`,
  `handlers.py`) was actually imported and executed against a
  sandboxed copy of the real Detective Derivative Canon (`/tmp`, never
  the repo itself) -- not simulated:
  - `list_eligible_targets()` against `NUM-PROD-000001`: 5 eligible
    Artworks, 8 eligible VoiceLines, matching the real cast.
  - A real `artwork.generate` job queued and processed end to end:
    created `NUM-ARTTAKE-000014`, a genuine 256x256px PNG on disk,
    `validation.passed=True`.
  - A real `voice.generate` job queued and processed end to end;
    `plan_production()` captured before and after -- byte-identical.
  - Six negative-path checks, each asserting the exact `ErrorCode`:
    idempotency-key/parameter mismatch, idempotent replay with the
    same target, nonexistent target entity, missing required
    parameter, unknown parameter name, and parameters supplied for a
    non-parameterized classic action.
  - A tampered-target revalidation test: a queued job's persisted
    target was rewritten to an ineligible entity, then the worker was
    run -- resulted in `SUPERSEDED`, not `RUNNING`.
  - A classic (non-parameterized) `review_animation` job, unrelated to
    this release's own two new action types, was run through the same
    sandboxed pipeline afterward and still succeeds -- confirming the
    v0.87-89.0 path is unmodified.
  - The real repository's own `knowledge/`/`var/` were confirmed
    untouched (`git status --porcelain`) after every test -- all
    writes landed in the `/tmp` sandbox only.
- **`ast.parse`**: every new/edited Python file (`errors.py`,
  `parameters.py`, `jobs.py`, `worker.py`, `handlers.py`,
  `production/__init__.py`, `commands/production.py`, and the three
  backend `production_jobs` files) parses cleanly.
- **`npx tsc -b`**: zero errors across `apps/studio/frontend` after
  `productionJobs.ts` and `ProductionStudio.tsx`/`.css`.


## v0.93.1 addendum -- "Targeted Actions" naming + current take status

A review of the Studio panel this doc describes made two concrete
requests: the section header ("Generate Artwork or Voice Take") named
today's two actions instead of the pattern, so it would have needed
renaming again the moment a third parameterized action type
(`animation.generate`, a future `publish.take`, ...) is registered;
and the Action/Target selects had no visible labels, only
`aria-label`, so the picker read like a diagnostic tool rather than a
producer-facing form.

**Rename.** The section header is now "Targeted Actions" -- names the
pattern, not the current two actions. `PARAMETERIZED_ACTIONS`'s own
labels ("Generate Artwork", "Generate Voice Take") still say exactly
what each option does; only the section-level heading needed to stop
over-specifying.

**Visible Action/Target labels.** Each `<select>` is now wrapped in
its own `<label>` with a real caption ("Action" / "Target") above it,
replacing the `aria-label`-only approach. No new backend surface --
purely `ProductionStudio.tsx`/`.css`.

**Current take status.** The second ask -- show the selected target's
current state before a producer queues another generation -- did need
new backend data: `ParameterizedActionTargetResponse` only ever
carried `id`/`label`. `numeria_forge.production.parameters.
EligibleTarget` gains `status_summary`/`take_count`/
`last_generated_at`, computed by a new `_target_status()` helper that
walks `HAS_ARTWORK_TAKE`/`HAS_VOICE_TAKE` outgoing from the target
entity via `KnowledgeQuery.related()` -- the identical edge
`compiler/stages/generate_missing_assets.py` and `reel/resolver.py`
already walk for the same take entities, not a new traversal. A take
counts as published the same way `resolve_book()` and every other
read path already treat it (`published: true`); "approved" means
`approval_status == "approved"` but not yet published, a real and
distinct state; anything else is a draft. `status_summary` is one of
four shapes: `"Published (attempt N)."`, `"Approved, not yet published
(M of N takes)."`, `"N draft take(s), none approved."`, or `"No take
generated yet."`. The Studio renders it as a line under the controls
once a target is selected.

`Job History`/`Take History` -- the reviewer's own explicitly-framed
"next major UI milestone" -- remains out of scope for this pass; the
new status line answers "what state is this target in right now," not
"what happened to it over time."

### Verification (v0.93.1)

- **Real runtime execution**: `list_eligible_targets()` re-run against
  the real Detective Derivative Canon (`NUM-PROD-000001`) confirmed
  all four `status_summary` shapes appear against genuine data --
  `"Published (attempt 3)."` for a 4-take Artwork, `"1 draft take,
  none approved."` for a 1-take Artwork, `"No take generated yet."`
  for Artworks with zero takes, and multiple `"Published (attempt
  N)."` VoiceLines with 1-4 takes each -- and `last_generated_at`
  matched the newest take's real `generation.requested_at` in every
  case. Read-only; no Canon writes.
- **`ast.parse`**: `parameters.py`, `production_jobs.py` (models),
  `production_jobs_service.py` all parse cleanly.
- **`npx tsc -b --force`**: zero errors across `apps/studio/frontend`
  after `productionJobs.ts`, `ProductionStudio.tsx`, and
  `ProductionStudio.css`.
- **`git status --porcelain`**: only the 6 intended files touched,
  plus the four pre-existing untracked leftovers unrelated to this
  change.
