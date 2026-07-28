# Production Workspace (v0.99.0)

Product feedback on the Studio's shape (after 30+ releases of adding
one standalone page per capability) put it plainly: "stop adding
standalone pages -- start making Production the center of the entire
Studio. Everything you've built over the last 30+ releases naturally
converges there." This release answers that by extending
`ProductionStudio.tsx` in place into a single workspace that answers
Status/Completion/Book/Artwork/Voice/Animation/Compiler/Diagnostics
for one Production without navigating anywhere else -- and by linking
out to the existing Book/Assets/Animation/Character Studios (each
pre-filtered for the current Production) for anything that's actually
editing, rather than duplicating their surfaces here.

## Architecture constraint, and how it was met

The brief was explicit: no new Canon entities, no new persistence
model, no duplicated business logic, Production remains the
aggregation boundary, existing Studios continue to own editing. This
release adds **zero new backend code**. Every field the Workspace
shows traces to an endpoint that already existed and was already
being called by some other page before v0.99.0:

| Workspace section | Backend call | Existing since |
| --- | --- | --- |
| Header (name/status/%/book) | `getProductionStatus()` -> `GET /api/production-studio/productions/{id}/status` | v0.85.0 |
| Planning tab | `getProductionPlan()` -> `.../plan` | v0.86.0 |
| Activity tab | `listProductionJobs()` -> `GET /api/productions/{id}/jobs` | v0.87.0 |
| Book/Artwork pipeline cards | `fetchProductionDashboard()` -> `GET /api/asset-management/production/{id}/dashboard` | v0.98.0 |
| Assets pipeline card, Animation counts | `fetchProductionAssets()` -> `GET /api/asset-management/production/{id}/assets` | v0.98.0 |
| Voice pipeline card, Targeted Actions | `listParameterizedActionTargets()` -> `GET /api/productions/{id}/parameterized-actions/{type}/targets` | v0.92.0/v0.93.1 |
| Publish tab's Compiler row | `getBuildHistory(1)` -> `GET /api/build/history` | v0.32.0 |

The only new frontend work was composing five already-callable
functions onto one page (`refreshPipelineData()` in
`ProductionStudio.tsx`, fetched in parallel via `Promise.allSettled`
so one failing panel doesn't blank the rest) and adding
`activeProductionId`/`setActiveProductionId` to `StudioContext.tsx`,
mirroring the existing `activeWorkspaceId`/`activeProjectId`
localStorage-persisted pattern exactly, so the selected Production
survives both a page refresh and a round trip through another Studio.

## Layout

`ProductionStudio.tsx` keeps its existing left rail (Production
picker, auto-select, create) and replaces the single long-scroll
board with:

- An always-visible header bar (name, warning-aware status badge,
  percent, book, last-activity time, Refresh) -- answers "is this
  Production okay?" before any tab is chosen.
- A seven-tab bar: Overview, Planning, Activity, Timeline,
  Diagnostics, Publish, Settings.
- **Overview**: the stage-summary/quick-stats card from v0.91.0,
  five Pipeline Cards (Book/Artwork/Voice/Animation/Assets, each with
  an "Open ->"/"Generate ->" action), and a Production Graph card (a
  fixed Production -> Book -> Artwork -> Voice -> Animation -> Assets
  chain -- not a data-driven traversal, since no existing resolver
  exposes Production dependencies as a real graph).
- **Planning**: unchanged Recommended Next Step + Targeted Actions
  from v0.86.0/v0.92.0/v0.93.1, now also reachable via a pipeline
  card's "Generate ->".
- **Activity**: the v0.87-90 Jobs list, relabeled Activity Feed,
  read-only, with relative timestamps and touched-entity-id lines
  pulled from each job's own `attempts[].result`.
- **Timeline**: the v0.91.0 horizontal pipeline, with a trailing
  Publish node.
- **Diagnostics**: unchanged from v0.91.0.
- **Publish**: a new checklist -- the same four stage states plus the
  Foundation-wide compiler's last recorded result, explicitly labeled
  "Compiler (Foundation-wide)" since this codebase has never scoped
  compilation to one Production.
- **Settings**: read-only identity fields; still points producers at
  `knowledge/**/entity.yaml` + "Refresh Canon" for edits, since no
  update/rename endpoint exists for a Production.

## Known limitations, called out rather than papered over

- **Voice has no standalone Studio to link to.** Voice authoring
  lives inside `CharacterStudio`'s `VoiceAuthoringPanel`, which has no
  production-scoping prop. The Voice pipeline card's "Generate ->"
  switches to the Planning tab and pre-selects the `voice.generate`
  Targeted Action instead, which already targets exactly the current
  Production.
- **Characters aren't Production-scoped anywhere in the backend** --
  no resolver ties a Character to a Production directly, only
  indirectly through artwork/voice targets. "Open Character Studio"
  navigates unfiltered.
- **The Production Graph is a fixed chain, not a real graph
  traversal.** There's no backend endpoint that returns Production
  dependencies as a graph; building one would have been exactly the
  "duplicated business logic" the brief said to avoid.

## Verification

- `tsc -b --noEmit` across `apps/studio/frontend` -- clean, zero
  errors.
- `git status --porcelain` -- exactly four files changed, all
  frontend, zero backend: `StudioContext.tsx`, `ProductionStudio.tsx`,
  `ProductionStudio.css`, `AssetManagementStudio.tsx` (seeds its
  `production_id` filter from `activeProductionId` on mount).
- Every backend route the new frontend code calls was confirmed
  present and correctly prefixed by reading the actual router files
  (`asset_management.py`, `build_explorer.py`, `production_studio.py`,
  `production_jobs.py`) -- no drift between the frontend's URLs and
  the backend's registered paths.
- Full pipeline exercised against the real repository (FastAPI isn't
  installed in this sandbox, so this bypasses the HTTP layer the same
  way v0.79.0's verification did, calling
  `numeria_forge.production`'s resolver/planner/jobs/assets/parameters
  functions directly against `NUM-PROD-000001`, "The Adventures of
  Detective Derivative"):
  - `resolve_production()`: 100% ready, all four stages `ready`,
    Animation stage carries 5 diagnostics (warnings, not errors --
    exercises the "Ready * N Warnings" badge state).
  - `plan_production()`: one recommended action
    (`resolve_warning:animation.missing-music`), three available,
    zero blocked.
  - `list_jobs()` / `list_assets()`: both empty for this Production --
    exercises the Activity Feed and Assets card empty states.
  - `list_eligible_targets("artwork.generate", ...)`: 5 targets, 1
    published, 3 not started.
  - `list_eligible_targets("voice.generate", ...)`: 8 targets, all 8
    published, 0 not started -- exercises the Voice pipeline card's
    fully-published state.
  - `build/studio/history.jsonl`'s real latest entry has
    `success: false, error_count: 1` -- exercises the Publish tab's
    failing-compiler branch honestly, rather than only ever being
    tested against a passing build.
