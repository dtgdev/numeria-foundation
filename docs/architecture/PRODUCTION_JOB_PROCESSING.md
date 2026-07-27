# Production Job Processing (v0.88.0)

## What this is

```
v0.87.0                         v0.88.0
Create and persist         ->   Claim, revalidate, and
valid approved jobs             process jobs
```

`numeria_forge.production.worker`: a standalone worker that claims the
oldest `queued` `ProductionJob`, re-resolves and re-plans its
Production *fresh* -- right there, immediately before letting it run
-- and either executes a normalized placeholder or marks the job
`blocked`/`superseded` if the Canon has moved on since it was queued.
v0.87.0 answered "what approved production work has been requested,
and can Numeria preserve that request safely?" This release answers
"how does Numeria reliably claim and process that approved work
without executing stale or duplicate actions?"

No real animation/artwork/voice/publishing handler exists yet -- that
stays out of scope, explicitly, for the release after this one. What
this release proves is that the claim -> revalidate -> run lifecycle
itself is sound: two workers can never claim the same job, a crashed
worker's claim eventually gets recovered, and a job's action is always
re-checked against a live plan before it's allowed to execute.

## The one rule this release is built around

> The worker must always rerun:
> `production = resolve_production(...)`
> `plan = plan_production(production)`
> before transitioning from `claimed` to `running`.

A job queued five minutes ago recommended an action that was valid
*then*. The Canon can change in the meantime -- an `AnimationDirection`
pointer removed, a stage regressing, another job already having done
the work. `revalidate_and_run()` is where that rule lives: it takes
the `ProductionJob` a claim already won, re-resolves the Production
and rebuilds the plan from scratch using a `KnowledgeQuery` the caller
built *this instant* (never one reused from claim time), and only then
decides what happens to the job:

- The Production no longer resolves at all, or `job.action_id` isn't
  in the fresh plan's `available_actions` anymore -- `superseded`.
  Something else already made this request moot.
- `job.action_id` is now in the fresh plan's `blocked_actions` --
  `blocked`, carrying the planner's own current blocking reason.
- `job.action_id` is still available -- the job moves to `running`,
  `execute_placeholder()` runs, and it finishes `succeeded`.

Every one of those three outcomes is recorded as exactly one
`ProductionJobAttempt`, whose new `result` field
(`{"placeholder": true, "outcome": ..., "message": ...}`) carries the
same shape regardless of which branch produced it -- so a future real
handler behind `execute_placeholder()`'s call site doesn't change what
attempt records look like, only how `outcome: "succeeded"` gets
produced.

## Durable queue ordering

Not a second index: `jobs.list_jobs()`'s own stable
`(created_at, job_id)` sort tuple *is* the queue order. It's derived
straight from each job record's own persisted fields, so there's
nothing else that could drift out of sync with the jobs themselves --
the same "one source of truth" instinct `var/production-jobs/` itself
was built on in v0.87.0.

## Atomic claiming

One exclusive-create marker file per job:
`var/production-jobs/claims/<job_id>.claim.json`, opened with
`os.O_CREAT | os.O_EXCL`. Two processes racing to create the same path
can never both succeed -- the OS guarantees exactly one winner, the
same primitive real lockfile-based systems rely on. `claim_next_job()`
walks the queue in order; a worker that loses a race on one candidate
simply tries the next, rather than giving up. After winning a claim,
it re-reads the job once more before committing to it, closing the
narrow window where the job was cancelled between the initial
candidate snapshot and the claim itself.

Verified directly: two simulated workers racing for the same single
queued job -- exactly one won the claim, the other received `None`.

## Leases and abandoned-claim recovery

A successful claim stamps `lease_expires_at = now + lease_seconds` on
the job (`ProductionJob` gained `claimed_by`, `claimed_at`,
`lease_expires_at`, and `attempt_count` fields this release). Nothing
renews a lease mid-processing -- no heartbeat, deliberately out of
scope. A lease is a pure timeout, not a live signal.
`recover_abandoned_claims()` scans every `claimed` job; any whose
lease has expired is returned to `queued`, its stale claim marker
deleted, so any worker (including the one that abandoned it) can pick
it up again. `process_one()` runs recovery first, before attempting
any new claim, so a single worker loop is self-healing without a
separate sweeper process.

Verified directly: a claim was backdated to an already-expired lease,
`recover_abandoned_claims()` returned it to `queued` with its claim
fields cleared, and a second worker successfully re-claimed it.

## The most important test: catching a stale job

A job was queued for `export_reel` against `NUM-PROD-000001` while its
`animation_direction` pointer was attached -- `export_reel` was
genuinely available at that moment. Before a worker processed it, the
pointer was removed from the Canon (simulating the Production
regressing in the time between queueing and processing). `process_one()`
was then called: `revalidate_and_run()` re-resolved the Production
fresh, saw the Animation stage was now `not_started`, found
`export_reel` no longer available, and moved the job to `blocked` --
without ever executing anything. The attempt record captured the
planner's own current reason ("Animation is not ready (not_started).").
The Canon was restored to its committed state immediately afterward.

This is the scenario the entire "always rerun resolve_production /
plan_production" rule exists to prevent: a worker executing an action
against Canon state that no longer matches what was true when the job
was approved.

## Normalized placeholder execution

`execute_placeholder()` is the only "handler" that exists in this
release: deterministic, always succeeds, does no real work --
`{"placeholder": true, "outcome": "succeeded", "message": "Placeholder
execution for '<action_id>' -- no real handler wired yet."}`. A future
release wires real animation/artwork/voice/publishing handlers in
behind this exact call site; this release's whole point is proving the
claim -> revalidate -> run lifecycle is sound before any of them
exist. The `try/except` around it that produces a `failed` job with
`ErrorCode.EXECUTION_ERROR` is defensive schema completeness -- the
placeholder itself never raises, so that path is unreachable in this
release's own code, but it means a later real handler that *can* raise
doesn't need a new job-status branch.

## Reachable job states, this release

v0.87.0 could only produce `queued`/`cancelled`. This release adds
`claimed`, `running`, `succeeded`, `blocked`, `superseded` (and
`failed`, reachable only via the unreachable defensive path above) to
what its own code paths can actually produce, out of the ten-state
model v0.87.0 defined in full.

## CLI

`forge production worker run` (`numeria_forge/commands/production.py`):
runs `run_worker_loop()` -- `--production-id` scopes to one
Production's queue, `--worker-id` (default: generated),
`--lease-seconds` (default 300), `--poll-interval` (default 2s, only
slept when the queue was empty), `--once` (equivalent to
`--max-iterations 1`), `--max-iterations`, `--json` (one job per
line). Prints each processed job; silent while polling empty.

`forge production worker recover`: runs `recover_abandoned_claims()`
on demand, independent of a worker's own automatic per-poll recovery
-- useful right after a worker process is known to have crashed,
without waiting for another worker's next poll.

`forge production job`/`jobs` (existing v0.87.0 commands) now also
print each job's claim/lease fields and its full attempt history via
the new `list_attempts()` call, so processing state is visible without
a new command.

`run_worker_loop()` itself gained a `production_id` passthrough
parameter this release -- it previously called `process_one()` without
forwarding the scoping option `process_one()`/`claim_next_job()`
already supported, which would have silently ignored
`--production-id`. Fixed before wiring the CLI flag.

## Backend

No new HTTP endpoints -- the worker is a standalone process
(`forge production worker run`), not something the Studio triggers
over HTTP; that stays true to the spec's own "standalone worker
process" requirement. `ProductionJobResponse`
(`apps/studio/backend/app/models/production_jobs.py`) gained
`claimed_by`, `claimed_at`, `lease_expires_at`, `attempt_count`, and a
new `attempts: list[ProductionJobAttemptResponse]` field, populated in
`production_jobs_service.py`'s `_to_response()` via `list_attempts()`
-- a cheap glob over `var/production-jobs/attempts/`, not a second
piece of state to keep in sync. Existing job/jobs/cancel endpoints
return the same richer shape automatically; no route changes.

## What deliberately stays out

Per the spec's own instruction, verbatim: "avoid connecting real
animation, artwork, voice, or publishing handlers. That belongs in the
following release." Also out, consistent with v0.87.0's own scope:
retry policy/backoff, lease renewal/heartbeats, a distributed
multi-process coordinator beyond the file-lock claim mechanism, and
any UI surface for triggering or observing the worker beyond the
richer job/attempt fields now returned by the existing endpoints.

## Verification

- **`ast.parse`**: every new/edited Python file (`production/worker.py`,
  `production/attempts.py`, `production/errors.py`, `production/jobs.py`,
  `production/__init__.py`, `commands/production.py`, and the backend
  `production_jobs` module) parses cleanly. `typer`/`fastapi`/`pydantic`
  remain uninstallable in this sandbox (no network access) -- the
  established verification ceiling for CLI/backend files.
- **`npx tsc -b`**: zero errors across `apps/studio/frontend` (no
  frontend files touched this release; confirmed no drift).
- **Full Canon validator sweep**: 22 validators, **0 errors**, 65
  warnings -- identical to the v0.85.0/v0.86.0/v0.87.0 baseline, as
  expected: this release adds no new Canon entities or content, only
  operational state under `var/` (gitignored).
- **Happy path, real data**: queued `mark_production_ready` against
  the real `NUM-PROD-000001` (Detective Derivative, its committed
  100%-ready state), processed it with `process_one()` -- claimed,
  revalidated, ran, `succeeded`, one attempt recorded with the
  normalized placeholder result shape.
- **Concurrent claim race**: two simulated workers called
  `claim_next_job()` against the same single queued job -- exactly one
  won, the other received `None`.
- **Abandoned-claim recovery**: a claim's `lease_expires_at` was
  backdated to the past; `recover_abandoned_claims()` returned the job
  to `queued` with claim fields cleared and the stale claim marker
  removed; a second worker then successfully claimed it.
- **Stale-job revalidation (the release's central rule)**: queued
  `export_reel` while `animation_direction` was attached and the
  action genuinely available; removed the pointer from the Canon
  before processing; `process_one()` correctly moved the job to
  `blocked` with the planner's live reason, rather than running it.
  Canon restored to its committed state immediately after.
- **Backend response shape, real data**: reproduced
  `production_jobs_service.py`'s `_to_response()` field-by-field
  against a real processed job and its attempt -- every new field
  (`claimed_by`, `claimed_at`, `lease_expires_at`, `attempt_count`,
  `attempts[]`) populated correctly from `numeria_forge.production`'s
  real return values.
- All `var/production-jobs/` test data created during verification was
  deleted afterward; nothing from this testing is committed.
