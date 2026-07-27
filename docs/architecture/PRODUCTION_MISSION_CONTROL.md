# Production Mission Control (v0.90.0)

## What this is

v0.85-89.0 built a complete Production system end to end -- status
rollup, planning, a durable job queue, a claiming worker, and real
governed handlers -- but the Studio frontend never caught up: the
center panel stayed an empty "select or create a Production" canvas
even with a Production already highlighted in the list, the Inspector
kept showing whatever unrelated Canon entity was last clicked in
another Studio, and nothing in the UI had ever called the v0.87-89
job API at all. This release closes that gap: selecting a Production
now immediately populates a real dashboard, and Production Studio
becomes the "mission control" surface the prior five releases were
building toward -- a status board, a recommended next action with a
one-click approve-and-queue, and live job history, all from data that
already existed.

This release is a frontend redesign responding directly to specific,
detailed UX feedback on the running app. No backend or `numeria_forge`
changes -- every field this release surfaces was already returned by
the v0.85/v0.86/v0.87/v0.88 endpoints; the gap was entirely that the
frontend had never wired an API client for the job/worker surface and
never lifted Production state above the one Studio component.

## The four changes

**1. Auto-select.** Previously, a Production appearing in the left
list and being *focused* were two different things -- the dashboard
only populated after an explicit click, even when exactly one
Production existed and was already visually highlighted. Now the
first Production (stable, alphabetical -- the same order the list
itself renders) is auto-selected the instant the list is non-empty
and nothing valid is already selected. The empty-canvas state is now
reserved for the genuinely empty case: no Production exists yet.

**2. Mission-control dashboard.** The center panel is no longer three
disconnected reads (a book selector floating above, a bare Story/
Artwork/Voice/Animation checklist, a separate "Next Step" line). It's
now, top to bottom: an overall progress hero (percent + ready/in-
progress badge), a compact per-stage checklist (Story/Artwork/Voice/
Animation, each with its own state glyph), the current recommendation
from `plan_production()` with an inline **Approve and Queue** button
that calls `createProductionJob()` directly, and a Jobs section
listing the Production's real job history (queued/claimed/running/
succeeded/failed/blocked/superseded, each with a status glyph) --
sourced from the v0.87-89 job API for the first time in the frontend.

**3. Left list enrichment + toolbar cleanup.** Each list row now shows
its own live status (percent + current-stage badge, e.g. "82% --
Animation"), fetched once per row via the same `getProductionStatus()`
call the dashboard itself uses -- not a second endpoint. The book
selector moved into the list panel's own header ("Production >
`<Book>`"), replacing a control that previously floated disconnected
above the list. The redundant small "New" button beside "+ New
Production" is gone; `StudioApplication.tsx`'s `renderToolbar()`
now returns `null` for `activeSection === "production"`, the same
pattern already used for Build Studio's own inline CTA.

**4. Inspector auto-switch.** The Inspector panel is computed
centrally in `StudioApplication.tsx` from a single global
`selectedEntity`, completely independent of any per-Studio state --
this is why it kept showing an unrelated entity while Production
Studio was active. This release adds a `ProductionFocus`-typed
callback (`onProductionFocusChange`), threaded from `ProductionStudio`
up through `StudioRouter` to `StudioApplication`, exactly mirroring
the existing `onOpenEntity`/`onViewRelationships` callback-lifting
pattern. `ProductionStudio` pushes a fresh `ProductionFocus` (status,
current stage, warnings, current job, recent jobs) every time its own
live data changes; whenever `activeSection === "production"` and a
focus is present, the Inspector renders that instead of the generic
entity-JSON dump -- Status, Current Stage, Warnings, Current Job, and
Recent Activity, matching the shape asked for directly. No Production
Studio content is duplicated into the Inspector's own component --
`StudioApplication` reads the same `ProductionFocus` object
`ProductionStudio` already computed for its own dashboard.

## New: the frontend job API client

`api/productionJobs.ts` (new) -- `listProductionJobs`,
`getProductionJob`, `createProductionJob`, `cancelProductionJob`,
`isTerminalJobStatus`. Field-for-field derived from the already-
verified `ProductionJobResponse`/`ProductionJobAttemptResponse`
backend models (`job_id`, `production_id`, `action_id`,
`action_label`, `status`, `claimed_by`, `claimed_at`,
`lease_expires_at`, `attempt_count`, `attempts[]`, etc.) -- a
structural cross-reference against `production_jobs_service.py`'s
`_to_response()`/`_to_attempt_response()` confirmed every field name
and nullability matches exactly. Kept as a separate module from
`api/productionStudio.ts`, mirroring the backend's own separate
`/api/productions/{id}/jobs` / `/api/production-jobs/{id}` namespace
from `/api/production-studio/...` (status/plan).

## Verification

- **`npx tsc -b`**: zero errors across `apps/studio/frontend` after
  two real issues surfaced and were fixed: (1) `ProductionFocus` was
  exported from `ProductionStudio.tsx` but not re-exported from the
  Studio's own `index.ts` barrel, breaking both
  `StudioApplication.tsx`'s and `StudioRouter.tsx`'s type-only
  imports; (2) the resulting import failure cascaded into three
  implicit-`any` errors on the new Inspector-rendering code, which
  resolved once the barrel export was fixed and `productionFocus`
  regained its real type.
- **Structural field cross-reference**: every field `productionJobs.ts`
  reads (`ProductionJob`/`ProductionJobAttempt`) checked directly
  against `apps/studio/backend/app/models/production_jobs.py`'s
  `ProductionJobResponse`/`ProductionJobAttemptResponse` and
  `production_jobs_service.py`'s `_to_response()`/
  `_to_attempt_response()` -- no live server available in this
  sandbox, so this is a structural check, not a live call; every name
  and nullability matched with no changes needed.
- **`ProductionFocus` shape cross-reference**: every field the new
  Inspector branch in `StudioApplication.tsx` reads
  (`productionId`, `name`, `bookTitle`, `overallPercent`,
  `overallReady`, `currentStage`, `warnings`, `currentJob`,
  `recentJobs`) checked against the `ProductionFocus` interface
  `ProductionStudio.tsx` actually exports and populates -- exact
  match.
- **Callback wiring**: confirmed `onProductionFocusChange` is threaded
  through all three layers with matching types --
  `ProductionStudio`'s `onFocusChange` prop, `StudioRouter`'s new
  `onProductionFocusChange` prop (passed straight through), and
  `StudioApplication`'s `setProductionFocus` passed as the handler.
- **CSS**: added `.numeria-inspector-list` to
  `StudioInspector.css` for the new Warnings/Recent Activity lists
  (previously would have inherited unstyled default browser bullets,
  inconsistent with the rest of the card-driven Inspector typography).
- No `numeria_forge`/backend files touched this release -- no
  `ast.parse` or Canon validator sweep needed; nothing in Canon or the
  compiler pipeline changed.

## What deliberately stays out

The long-term "operational cockpit" mockup's `Recommended Next Step +
Reason` text is already present via `plan_production()`'s own
`current_recommendation`/`reason` fields (unchanged since v0.86.0);
this release surfaces it more prominently but adds no new planning
logic. No polling/auto-refresh was added -- the dashboard refreshes on
selection change and after a successful "Approve and Queue," matching
every other Studio's own manual-refresh convention; a live-updating
job status (e.g. watching a `running` job become `succeeded` without
re-selecting) is a reasonable future addition but wasn't asked for
here and would need a decision about polling interval / websocket use
that's out of scope for a UX pass.
