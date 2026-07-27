# Producer Planning Foundation (v0.86.0)

## What this is

`plan_production()`, and the `ProductionPlan` it returns: given a
`ResolvedProduction` (v0.85.0's own Story/Artwork/Voice/Animation
status board), calculate the valid next actions -- deterministically,
from `STAGE_ORDER` and each stage's `StageState`, never from an LLM.
This is the release the spec explicitly wanted *before* an autonomous
AI Producer: "The next release should establish deterministic
production planning before introducing autonomous AI decisions."

A `ProductionPlan` is a second, purely-derived read-only view over the
exact same `ResolvedProduction` the Dashboard already renders -- not a
new Canon entity, not a stored field, not something that survives
between requests. Ask again and it's recomputed from whatever the
Canon says right now.

## Is / isn't

**Is:** a rule engine over four stages' readiness states and their own
diagnostics, producing one recommended action (with a reason), a list
of actions that are legal right now, and a list of actions that are
blocked (with why). Read-only with respect to the Canon -- `plan_
production()` performs zero writes, same as `resolve_production()`
before it.

**Isn't**, per the spec's own explicit "what should remain out" list:
LLM-generated plans, automatic execution, background queues, provider
invocation, cost tracking, retry scheduling, YouTube/TikTok
publishing. This release answers *what should happen next* -- it does
not perform it. "AI may propose. The governed production system
decides what is valid" -- this release is the "governed production
system" half of that sentence; an AI Producer that proposes *among*
these valid actions is explicitly future work (the spec's own v0.88.0).

## The rule engine

```
ResolvedProduction (v0.85.0's own four-stage status board)
      |
      v
build_plan()  -- numeria_forge.production.planner (pure function, no I/O)
      |
      v
ProductionPlan
  (current_stage, completion_percent,
   recommended_actions, available_actions, blocked_actions, diagnostics)
```

`plan_production(production_id, *, query, compiled_root, music_root=None)`
is a thin wrapper: it calls `resolve_production()` (unchanged, v0.85.0)
and hands the result to `build_plan()`, a pure function that reads
only the `ResolvedProduction` it's given -- no Canon access, no I/O.
The two are kept separate the same way `resolve_animation()`'s own
internal helpers are kept separate from its top-level entry point, so
the rules themselves are unit-testable against a hand-built
`ResolvedProduction` without a real Canon (this release's own
verification did exactly that before ever touching real data).

### Determining `current_stage` and the recommended action

`build_plan()` walks `STAGE_ORDER` (`story`, `artwork`, `voice`,
`animation` -- the same fixed tuple v0.85.0 established, still no
graph solver) and finds the first stage that isn't `READY`:

- **Story / Artwork / Voice not ready** -> a fixed remediation action
  (`resolve_story`, `resolve_artwork`, `run_voice_workflow`), reasoned
  from that stage's own first ERROR-severity diagnostic if one exists.
- **Animation `not_started`** -> `attach_animation_direction`
  ("Create or attach an AnimationDirection"), reasoned with the
  spec's own worked-example sentence verbatim when every upstream
  stage is already `READY`: *"Production references a ready Book, but
  no AnimationDirection is attached."*
- **Animation `in_progress`** (has ERROR-severity diagnostics) ->
  `resolve_animation_errors`, reasoned from `resolve_animation()`'s
  own first ERROR diagnostic.

If every stage is `READY`, `build_plan()` instead scans for the first
outstanding WARNING-severity diagnostic across the stages, in
`STAGE_ORDER`, and recommends resolving it -- `animation.missing-music`
becomes `"Resolve missing music warning"` by stripping the diagnostic
code down to its suffix and replacing hyphens with spaces, matching
the spec's own worked example exactly.

`current_stage` is that first non-`READY` stage's name, or
`STAGE_ORDER[-1]` ("animation") if everything is `READY` -- matching
the spec's own `ProductionPlan` example, which shows
`current_stage="animation"` at `completion_percent=100`.

### Determining `available_actions` and `blocked_actions`

Three fixed, always-considered actions, each gated on a simple
condition derived from the Animation stage (the only stage a
Production's own `animation_direction` pointer controls):

| Action | Available when | Blocked when |
|---|---|---|
| `review_animation` | Animation stage state != `not_started` (an `AnimationDirection` is attached, ready or not) | never listed at all if no direction is attached yet -- there's nothing to review |
| `export_reel` | Animation stage is `READY` | Animation stage isn't `READY`, reason names the current state |
| `mark_production_ready` | `resolved.overall_ready` is `True` (every stage `READY`, no ERROR-severity graph diagnostics) | otherwise, reason: "Not all stages are ready yet." |

`review_animation` deliberately never appears in `blocked_actions` --
before a direction is attached there's nothing to review yet, so it's
simply absent, not blocked. This reproduces the spec's own scenario-1
worked example precisely: two blocked actions (export, mark-ready),
zero available, and `review_animation` mentioned nowhere.

## Explainability

Every `ProductionAction` on every list -- recommended, available, or
blocked -- carries a `reason` string. For blocked actions the reason
names what's not ready; for the recommended action it explains why
that specific remediation applies right now (drawing on the
underlying stage's own diagnostics wherever one exists, falling back
to a generic "X is not yet ready" only when a stage has no diagnostics
of its own to quote).

## `Production` entity: reachable-but-undocumented "Book missing" rule

The spec's own rule table also lists "Book missing -> attach or create
Book." `resolve_production()` itself already raises
`ProductionResolutionError` before a `ResolvedProduction` can even
exist if the `book` pointer doesn't resolve -- so that rule is
documented in `planner.py`'s own module docstring for completeness,
but it is not reachable through `plan_production()`; a caller sees the
resolution error first, the same way a broken `book` pointer already
short-circuits `resolve_production()` one layer down.

## CLI

`forge production plan PRODUCTION_ID [--reels-root] [--music-root]
[--json]` (`numeria_forge/commands/production.py`): calls
`plan_production()` and prints the recommended action with its reason,
then available actions, then blocked actions with their reasons.
Read-only, mirrors `forge production status`'s own shape.

## Backend and frontend

`GET /api/production-studio/productions/{production_id}/plan`
(`apps/studio/backend/app/routers/production_studio.py`) -- kept under
the existing `/api/production-studio` prefix rather than the spec's
own illustrative `/api/productions/{id}/plan`, for consistency with
`.../status` right above it on the same router; both resources belong
to the same Production Studio surface.

The Production Dashboard (`ProductionStudio.tsx`) gains a "Next Step"
section, fetched alongside status whenever a Production is selected or
refreshed: the single recommended action and its reason, plus compact
available/blocked lists underneath. When there's nothing outstanding
(no recommended action at all -- every stage `READY` and no warnings),
it shows a plain "fully ready" success message instead.

## Verification

- **`ast.parse`**: every new/edited Python file (`production/planner.py`,
  `production/__init__.py`, `commands/production.py`, and the backend
  `production_studio` module) parses cleanly. `typer`/`fastapi`/
  `pydantic` remain uninstallable in this sandbox (no network access),
  so this is the established verification ceiling for CLI/backend
  files in this codebase.
- **`npx tsc -b`**: zero errors across `apps/studio/frontend`.
- **Full Canon validator sweep**: 22 validators, **0 errors**, 65
  warnings -- identical to the v0.85.0 baseline, as expected: this
  release adds no new Canon entities, relationships, or content, only
  a derived read-only view.
- **Rule unit checks**: `build_plan()` run against two hand-built
  `ResolvedProduction` objects reproducing the spec's own two worked
  examples verbatim -- both matched exactly (recommended/available/
  blocked action ids, labels, and reasons).
- **Real data, both scenarios**: ran `plan_production()` against the
  real `NUM-PROD-000001` (Detective Derivative) twice. With the
  `animation_direction` pointer temporarily removed: `current_stage=
  "animation"`, `75%`, recommended `attach_animation_direction`
  ("Production references a ready Book, but no AnimationDirection is
  attached."), two blocked actions (export, mark-ready), zero
  available -- exact match to the spec's scenario 1. With the real
  `NUM-ANIMDIR-000001` pointer restored: `current_stage="animation"`,
  `100%`, recommended `resolve_warning:animation.missing-music`
  ("Resolve missing music warning"), three available actions (review,
  export, mark-ready), zero blocked -- exact match to the spec's
  scenario 2. The Production entity was restored (`git checkout`) to
  its committed, ready state immediately after the test.

## What deliberately stays out

Per the spec's own list, verbatim: LLM-generated plans, automatic
execution, background queues, provider invocation, cost tracking,
retry scheduling, YouTube/TikTok publishing. The spec's own
progression names where each lands: v0.87.0 executes valid actions
through a queue, v0.88.0 lets an AI Producer choose among valid plans.
Nothing in this release's `ProductionAction`/`ProductionPlan` schema
forecloses either -- an action is a plain `(id, label, reason)` triple,
not a closed command type wired to an executor.
