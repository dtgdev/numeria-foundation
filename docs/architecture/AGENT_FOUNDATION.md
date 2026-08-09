# Agent Foundation (v7.2.0)

## What this is

The v7.2.0 PRD, "Foundational Architecture Release," asked for something
v7.1.0 explicitly declined to build: not decorative agent labels, but a
real internal orchestration model. Verbatim: "One Producer owns the
journey. Specialist agents own domain expertise. All agents share the
same production context and obey the same Canon truth." Not a chatbot,
not multiple assistants exposed to the creator, not a rewrite of any
existing deterministic system -- a formal `Agent`/`AgentRegistry`/
`ProductionContext`/`AgentTask`/`AgentResult`/`Producer`/`Orchestrator`
contract wrapped around what already exists.

Before writing a line of code, this release re-read every real system it
was about to wrap: `numeria_forge.production` (`resolver.py`, `planner.py`,
`jobs.py`, `worker.py`, `handlers.py`, `parameters.py`, `assets.py`,
`scene_pipeline.py`, `release.py` -- v0.85.0 through v5.0.0),
`numeria_forge.generation` (v0.96.0/v1.6.3, the provider-independence
framework), and the frontend Creative Workflow Engine
(`characterProductionLadder.ts`, v6.0.0/v7.0.0, and v7.1.0's
`producerVoice.ts`). The conclusion, confirmed by close reading rather
than assumption: roughly 90% of the execution machinery this PRD's
vocabulary describes already exists -- job creation, claim/revalidate/run,
a handler registry, a deterministic planner, a provider registry, a
governed release write. What's genuinely new is a thin, honest, typed
boundary around it: a domain-identity `Agent` abstraction grouping
related action ids under a named specialist, an `AgentRegistry` keyed by
domain instead of action id, a `ResultCategory` failure taxonomy mapped
deterministically from the existing `JobStatus`/`ErrorCode` vocabularies,
a formal `Blocker` type, a canonical `ProductionState` shape merging
`ProductionPlan` + `ResolvedProduction` into the PRD's own
`steps[]/overall_status/percent_complete/next_step/blockers[]` shape
(explicitly answering the PRD's own warning: "do not add yet another
progress calculation" -- this module computes nothing the planner didn't
already compute), and the orchestration loop itself.

A mid-session architecture message from the person requesting this work
refined the design further: split what would have been a single
`Producer` class into a deterministic `Orchestrator` (resolve state,
select the owning Agent, execute one task) and a thin, narration-only
`Producer` (persona framing, the run-loop) sitting on top of it -- so
the dependency direction stays clean: Producer depends on Orchestrator,
Orchestrator depends on AgentRegistry, Agents never reach back up into
either. That message also grounded the richer `AgentResult` fields
(`warnings`, `blocker`, `requires_human_decision`, `decision_prompt`,
`decision_options`) in something this Foundation could honestly support:
the real draft-take comparison workflow (`ArtworkTakeComparison`/the
Take Gallery, v1.14.2/v1.28.0) already lets a human compare two
un-approved takes -- so `requires_human_decision` is populated from that
real signal, never fabricated.

## What shipped

### `numeria_forge.agents` -- the backend package

Nineteen files under `packages/numeria-forge/src/numeria_forge/agents/`:

- **`contract.py`** -- `Agent`, the one interface every specialist
  implements: `id`/`name`/`domain`/`capabilities` as class attributes,
  `can_handle()` (exact match or `resolve_warning:`-style prefix match),
  `prepare()` (identity by default), `execute()` (abstract), `validate()`
  (checks `category == COMPLETED`), `summarize()` (one line, reusing
  `result.message` verbatim -- never a re-authored summary that could
  drift from what actually happened).
- **`registry.py`** -- `AgentRegistry`: register/get/list_agents/
  by_capability, keyed by domain, registration-order deterministic --
  the same "first registered wins" rule the frontend's own
  `resolveWorkflow()` already established one layer up.
- **`context.py`** -- `ProductionContext`: one `KnowledgeQuery` plus
  `compiled_root`/`music_root`/`knowledge_root`/`acting_as`, built once
  per Producer run, a strict superset of `production.handlers.
  HandlerContext` so `.handler_context()` is a pure field projection.
- **`task.py`** / **`result.py`** -- `AgentTask` (production_id,
  action_id, parameters, note, idempotency_key) and `AgentResult`
  (outcome, `ResultCategory`, message, changed/created entity ids,
  artifact paths, warnings, blocker, human-decision fields,
  `is_placeholder`, job_id), plus `categorize_job()` (the one
  `JobStatus` -> `ResultCategory` mapping every job-backed Agent uses),
  `from_job()`, `from_release()`, `human_decision_required()`.
- **`blocker.py`** -- `Blocker`, one shape reused at both the
  whole-Production level (`state.py`, from `ProductionPlan.
  blocked_actions`) and the single-task level (`AgentResult.blocker`).
- **`state.py`** -- `ProducerState` (READY/WORKING/WAITING_FOR_HUMAN/
  BLOCKED/TASK_COMPLETE/READY_TO_PUBLISH/PUBLISHED, `PUBLISHED` honestly
  documented as unreachable this release -- no field on `Production`'s
  own Canon schema yet records "this has been published" for
  `plan_production()` to read back), `ProductionState`/`ProductionStep`/
  `NextStep`, `compute_producer_state()`, `build_production_state()`.
- **`orchestrator.py`** -- `Orchestrator`: `resolve()` (one
  `resolve_production()` read, reused for both the plan and the raw
  resolved state), `state()`, `execute_task()` (dispatch via
  `AgentRegistry.by_capability()`), `run_next()` (the mandatory
  refresh-after-every-task rule, via an optional `rebuild_context`
  callable).
- **`producer.py`** -- `Producer`: the persona-facing facade.
  `frame_next_step()`/`frame_result()`/`frame_blocker_state()` narrate
  real state in one sentence each, reusing the same register v7.1.0's
  `producerVoice.ts` established; `execute_next()` runs one step;
  `run_until_blocked()` implements the requester's own "repeat until
  READY_TO_PUBLISH" loop, stopping honestly at the first non-`COMPLETED`
  result, `READY_TO_PUBLISH` (publishing is always an explicit,
  separate call), or a safety step cap.
- **`specialists/`** -- seven Agents, each scoped to what's real:
  - `ArtDirectorAgent`, `VoiceDirectorAgent`, `AnimationDirectorAgent`
    execute real work through the existing `production.jobs`/
    `production.worker` lifecycle (`_execution.py`'s shared
    `run_job_task()` helper) -- `resolve_artwork`/`resolve_voice`/
    `attach_animation_direction`/`resolve_animation_errors` route to
    `human_decision_required()`; `artwork.generate`/`voice.generate`/
    `review_animation`/`export_reel` run real jobs.
  - `PublishingAgent` wraps the real governed write,
    `production.release.release_book()` (v5.0.0), for a new
    `release_book` action id (not in the classic `ACTION_CATALOG` --
    representing this direct, non-job write path honestly);
    `mark_production_ready` still runs through the job path, and its
    result message is rewritten to explain it's a placeholder no-op
    since no real handler exists for it yet.
  - `StoryAgent` has exactly one real capability
    (`resolve_story`) and honestly reports it as human-only.
  - `CharacterAgent` and `LearningAgent` are registered with
    **zero** capabilities -- no backend `production.planner` action
    exists for either domain (Character readiness lives entirely in
    the frontend `characterProductionLadder.ts`; Learning Model
    authoring lives in Book Studio's own backend endpoint, not
    `production.planner`). Documented as an honest gap, never a
    fabricated capability.
- **`__init__.py`** -- top-level exports (`Agent`, `AgentRegistry`,
  `AgentResult`, `AgentTask`, `Orchestrator`, `Producer`,
  `ProductionContext`, `ProductionState`, the seven specialist classes,
  `register_default_agents()`, and every supporting type/function).

### `forge agents` -- the developer diagnostic CLI

Per the PRD's own explicit allowance (§28): "a temporary developer-
oriented diagnostic UI (not final consumer UI) [is] acceptable." No
consumer-facing surface was built this release -- the Google-simple
home page stays exactly where the requester put it, deferred to a
hypothetical v7.3.0.

- `forge agents list` -- the seven registered specialists and their
  real capabilities, no Canon read required.
- `forge agents status <production_id>` -- the canonical
  `ProductionState`, read through `Producer.status()` and narrated in
  the Producer's own plain language. Read-only.
- `forge agents run <production_id>` -- one arbitrated step: dispatch
  to the owning Agent if executable, print the freshly recomputed
  state. The only command here that writes anything, and only through
  already-governed paths (`production.jobs`/`production.worker`/
  `production.release`).
- `forge agents run-loop <production_id> [--max-steps]` -- the full
  run-until-blocked loop, printing each step's narration in order.

## Flagship proof (PRD §28)

Run against both real Productions this session's research identified,
mirroring the same "prove it on both" pattern v5.0.0 established:

- **`NUM-PROD-000002` (Vector: Finding the Way Home)** -- real,
  currently `scenes` stage, 0% complete. `Producer.status()` correctly
  reports `overall_status: blocked`, `percent_complete: 0`, and
  `frame_blocker_state()` narrates "Blocked: Export reel. Animation is
  not ready (not_started)." `run_until_blocked()` runs exactly one
  iteration, finds nothing in `available_actions`/`recommended_actions`,
  and stops -- honestly reporting nothing executable rather than
  inventing work. This is the PRD's own named worked example, proven
  against its real, currently-blocked state rather than fabricated
  progress.
- **`NUM-PROD-000001` (The Adventures of Detective Derivative)** -- real,
  100% ready, never released. `Producer.status()` reports
  `overall_status: ready_to_publish`. `Producer.execute_next()`
  dispatched the real next step (`review_animation`) to
  `AnimationDirectorAgent`, which ran the actual
  `production.jobs`/`production.worker` lifecycle end to end: a real
  `ProductionJob` (`job-084c58f1beaa`), a real `ProductionAsset`
  (`NUM-PRODASSET-000001`) recorded per v0.94.0's governed-asset
  discipline, a real readiness artifact written to
  `build/reels/NUM-REEL-000001/animations/`, and an honestly narrated
  result: "Animation Director: Reviewed 'NUM-ANIMDIR-000001' -- ready, 5
  readiness diagnostic(s) (0 error, 1 warning)." State recomputed after
  (the mandatory-refresh rule) still correctly shows
  `ready_to_publish`.

## Verification performed

- All 19 new files parse cleanly (`ast.parse`); `cli.py` and
  `commands/agents.py` parse cleanly after CLI wiring.
- Real execution (not mocked) via `PYTHONPATH=src python3`, against the
  actual Canon in this repository -- the same constraint-driven approach
  established earlier this session, since `rich`/`pydantic`/`fastapi`
  aren't installable in this sandbox but `numeria_forge.agents` itself
  never imports them (only the CLI layer does).
- `register_default_agents()` produces the correct seven Agents with
  the correct declared capabilities.
- `Producer.status()` against both real Productions produces correct,
  differentiated `ProductionState` (`ready_to_publish` for Detective
  Derivative, `blocked` for Vector), correct step-by-step state, and
  correctly narrated next-step/blocker messages.
- A full one-step execution (`Producer.execute_next()`) against
  Detective Derivative ran a real job through the real worker lifecycle,
  produced a real governed `ProductionAsset`, and correctly refreshed
  state afterward.
- **Determinism**: `Producer.status()` called twice against a freshly
  rebuilt `ProductionContext` (fresh `KnowledgeQuery` each time) for
  both real Productions produces byte-identical `ProductionState.
  to_dict()` output. `register_default_agents()` produces the same
  registration order across independent registry instances.
- No pytest suite was added for this package. This mirrors this
  codebase's own existing precedent: the `numeria_forge.production`
  package it wraps (v0.85.0 through v5.0.0) has never had a committed
  `tests/production/` suite either -- its verification has always been
  real-sandbox execution against real repository data, documented in
  its own architecture docs, not synthetic pytest fixtures. Following
  that same discipline here (rather than writing tests that assert
  against a real repository but were never actually run, since
  `pytest`/`rich`/`pydantic` cannot be installed in this sandbox) keeps
  every verification claim in this document actually true rather than
  merely plausible.

## Declined (and why)

- **A new consumer-facing UI.** Out of scope per the requester's own
  stated sequencing ("first build the agent foundation correctly, then
  build the Google-simple page on top of it") -- deferred to a
  hypothetical v7.3.0. `forge agents` is explicitly the PRD's own
  allowed "developer/test-mode diagnostic" substitute.
- **Bridging the frontend Character Production Ladder and this backend
  Production entity.** Confirmed (again, via direct reading of both
  systems) to be two genuinely separate scopes -- the frontend ladder
  is Character-scoped and reads Canon in the browser; the backend
  `Production` entity is Book/Reel-scoped. `ProductionContext`'s own
  docstring documents this gap explicitly rather than pretending
  `CharacterAgent` has real capabilities it doesn't.
- **Removing or rewriting any existing deterministic workflow engine.**
  `characterProductionLadder.ts`, the Creative Workflow Engine,
  `production.planner`/`production.jobs`/`production.worker`/
  `production.release` are all untouched -- this release is a wrapper,
  never a replacement.
- **Fake `intent` enums** (`CREATE_CHARACTER_VOICE` and similar, from an
  early architecture sketch). The real `action_id` vocabulary
  (`"voice.generate"`, `"review_animation"`, ...) already plays that
  exact role; inventing a parallel enum would be translation for its
  own sake, not real structure.
- **Autonomous background agents, multi-agent free-form chat, agent
  avatars/personas, cross-device sync, an agent marketplace,
  user-selectable agents.** All explicitly out of scope per the PRD's
  own verbatim list; none of it was built.
- **A `PUBLISHED` `ProducerState` that's actually reachable.** No field
  on `Production`'s Canon schema records a durable "this was published"
  fact yet, even though `release_book()` now does write a real
  `release`/`release_history` block -- nothing in `production.models`/
  `production.planner` reads it back into stage/plan state. Claiming
  `PUBLISHED` is reachable here would be exactly the "agent theater"
  this Foundation's own governing rule (PRD §26) exists to prevent.
  `READY_TO_PUBLISH` is this release's honest terminal state.

## Files changed

- `packages/numeria-forge/src/numeria_forge/agents/__init__.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/contract.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/registry.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/context.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/task.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/result.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/blocker.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/state.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/orchestrator.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/producer.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/specialists/__init__.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/specialists/_execution.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/specialists/character.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/specialists/story.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/specialists/artwork.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/specialists/voice.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/specialists/animation.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/specialists/learning.py` (new)
- `packages/numeria-forge/src/numeria_forge/agents/specialists/publishing.py` (new)
- `packages/numeria-forge/src/numeria_forge/commands/agents.py` (new)
- `packages/numeria-forge/src/numeria_forge/cli.py` (wire `forge agents`)
- `docs/architecture/AGENT_FOUNDATION.md` (new, this file)
