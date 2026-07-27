# Production Mission Control -- v0.91.0 addendum

v0.90.0's `docs/architecture/PRODUCTION_MISSION_CONTROL.md` covers the
original mission-control redesign. This addendum covers v0.91.0: a
direct response to detailed UX feedback on that redesign (screenshots
+ a structured critique, scored 9.2/10 with five specific
improvements and one architectural suggestion). Both releases touch
only `ProductionStudio.tsx`/`.css` -- no backend or `numeria_forge`
changes in either.

## The fix: "100% -- Ready" contradicting an open warning

The single issue flagged as "the biggest issue": the Overview showed
`Overall: 100% -- Ready` immediately above a "Resolve missing music
warning" recommendation and an `animation.missing-music` WARNING
diagnostic. Read together, that's a contradiction.

Traced to `resolver.py`'s `ResolvedProduction.overall_ready`, which is
deliberately "no ERROR blocks" only -- a WARNING-severity diagnostic
doesn't prevent a stage from being `ready`, by design (the property's
own docstring: "mirrors `ResolvedAnimationManifest.ready`'s own 'only
ERROR blocks' rule"). That's the correct domain rule, not a bug --
warnings are advisory, not blocking -- so this release does not touch
`resolve_production()`, `ResolvedProduction`, or `overall_ready`/
`overall_percent`. Changing what "ready" means would ripple into the
planner, the CLI, and every other consumer of that property for a
presentation problem.

Instead, `overallReadiness()` (new, in `ProductionStudio.tsx`) computes
a warning count across `graph_diagnostics` and every stage's own
`diagnostics`, and the headline now says what's actually true:

- `overall_ready` and 0 warnings -> Badge "Ready", tone `success`
- `overall_ready` and N warnings -> Badge `"Ready · N Warning(s)"`, tone `warning`
- not `overall_ready` -> Badge "Not Ready", tone `danger`

This was one of the three options the feedback itself suggested
("Production Ready / 1 Warning") -- chosen over changing the percent
number itself (e.g. showing "97%"), since the percent is a real,
documented, stage-count-based figure other things (the planner, the
CLI) also report, and silently diverging the Studio's own percent
from that would just move the contradiction rather than resolve it.

## The restructure: Overview / Planning / Execution / Diagnostics

The feedback's own architectural suggestion mapped directly onto the
existing domain pipeline (`resolve_production() -> plan_production()
-> Production Jobs -> Worker -> Diagnostics`). This release adds a
small uppercase eyebrow label above each Card (reusing the Inspector's
own `.studio-inspector-eyebrow` visual language) so the four sections
are visible, while keeping the exact top-to-bottom flow the feedback
itself praised as "exactly the flow a producer expects":

```
Overview      (eyebrow) -- Book/Name/Refresh, Overall hero + warning-
                            aware label, per-stage summary, quick
                            stats (jobs / warnings / last activity)
Planning      (eyebrow) -- Recommended Next Step, Approve and Queue,
                            available/blocked action lists
Execution     (eyebrow) -- Jobs (unchanged from v0.90.0)
Timeline                -- the visual pipeline (see below); kept as
                            its own card between Execution and
                            Diagnostics rather than folded into
                            Overview, so the flow order stays exactly
                            what was praised
Diagnostics   (eyebrow) -- every graph-level and per-stage diagnostic,
                            grouped by source, moved out of the
                            Timeline card into its own section
```

The old single "Dashboard" card's Recommended-Next-Step block became
its own "Planning" card; the old Jobs card is now labeled "Execution";
a new "Diagnostics" card holds every diagnostic that used to be nested
inside each Timeline node.

## The Overview card, enriched

Per the "GitHub repository summary" ask: the Overview card now also
shows, under the existing per-stage badge summary, a quick-stats row
with the job count, the warning count (the same count driving the
readiness label above), and a "Last activity" chip. The last-activity
figure is deliberately sourced from the most recent job's own
`updated_at`, not a page-fetch timestamp -- `ProductionStatus` itself
carries no timestamp (it's a live computation, not a stored record,
per `api/productionStudio.ts`'s own docstring), and a "when did this
page load" figure would misrepresent itself as production history.
Omitted entirely when no job has ever run.

## The visual pipeline

The Timeline card's vertical "Story / down-arrow / Artwork / ..." list
became a horizontal row of glyph+label nodes connected by horizontal
line connectors -- "much faster to read," per the feedback's own
mockup. Falls back to a vertical stack with vertical connectors under
900px viewport width, so the dependency order stays legible on
narrow screens rather than disappearing. Ready/in-progress state is
now shown via node border + glyph color, not just the badge text.

## What stays out, and why

Two of the feedback's five improvement items were explicitly marked
"Eventually" by the feedback itself and are deliberately deferred:

- **Live job progress** (a running job showing a percent bar / ETA).
  No backend support exists for incremental job progress -- the
  worker (v0.88.0) reports only terminal outcomes per attempt, never
  a percent-complete mid-run. Adding this would mean the worker
  itself reporting progress checkpoints, a real scope addition to the
  job/attempt schema, not a frontend change.
- **Parameterized Approve and Queue** (e.g. picking a specific music
  asset before queuing `resolve_animation`-adjacent work). The
  feedback's own phrasing anticipates this needs "you'll probably
  expose parameters" -- `ProductionJob`/`create_job()` (v0.87.0)
  carry no per-action parameter payload today; adding one is a job
  schema change, not a UI-only fix.

Both remain real candidates for a future release once the underlying
job/worker schema supports them.

## Verification

- **`npx tsc -b`**: zero errors across `apps/studio/frontend`, both
  immediately after the JSX restructure and again after the dead-CSS
  cleanup pass (`.numeria-production-timeline-list`/`-node`/`-arrow`
  removed once the vertical Timeline list was replaced -- confirmed
  unused via `grep` across the whole frontend tree before deleting).
- **Structural read-through**: the full rendered JSX tree was read
  back after the restructure to confirm the section order matches the
  flow diagram above, that every previously-existing piece of content
  (graph diagnostics, per-stage diagnostics, action lists, job list)
  still renders somewhere, and that `overallReadiness()`/
  `countWarnings()`/`formatRelativeTime()` are each called with the
  real `ProductionStatus`/`ProductionJob` shapes already established
  in v0.90.0 -- no new API surface, no backend changes.
- No `numeria_forge`/backend files touched -- no `ast.parse` or Canon
  validator sweep needed for this release.
