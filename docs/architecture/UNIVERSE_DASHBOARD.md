# Universe Dashboard (v1.10.0 -- "Universe Dashboard Experience Redesign")

## Why

The original Universe Dashboard (v0.14.0-era `DashboardStudio.tsx`) was a
diagnostics page: a health ring computed from a crude, ad-hoc client-side
heuristic (`engine/NumeriaEngine.ts`'s `directorService.validateUniverse()`
-- only checked for zero graph neighbors, a missing `educational_mission`,
or a missing `mathematical_role`), a hardcoded stat grid of entity-type
counts, and every single validation finding rendered as its own repeated
warning card. It answered "what's broken" and nothing else -- not what the
creator is building, how far along it is, or what to do next.

This release rebuilds the Dashboard as a creator-facing production command
center: Hero -> Production Journey -> Current Productions -> Universe
Health -> Recent Activity -> Recommended Next Actions, answering "what am I
building / how far along / what's next / what blocks publication" within
five seconds, without scrolling.

Per the spec's own Backward Compatibility section: **no Canon schema
changes, no production schema changes, no validator behavior changes, no
compiler behavior changes.** Only presentation and aggregation change.

## What already existed vs. what's new

Most of the hard logic this release needed already existed from earlier
releases and just needed to be surfaced at the dashboard level -- the same
"no new endpoint, the graph already has it" discovery pattern this
codebase has followed since `bookProfile.ts`:

- **Production Journey / Production Readiness** -- `production_studio`'s
  `GET /api/production-studio/productions/{id}/status` (v0.85.0) already
  resolves Scenes/Story/Artwork/Voice/Animation stage state and an overall
  readiness percent. This release only adds the three stages Production
  itself doesn't track (World, Characters, Book) by deriving them
  client-side from already-loaded `entities`, and appends a placeholder
  "Short Video" stage (export of Animation, not yet a governed stage).
- **Recommended Next Actions** -- `GET /api/production-studio/productions/
  {id}/plan` (v0.86.0, "Producer Planning Foundation") already computes a
  deterministic `recommended_actions` list with reasons. This release only
  ranks them (blocking > publication > production > optimization, per spec
  priority rules) and routes every action to Production Studio via the
  pre-existing `activeProductionId`/`setActiveProductionId` cross-Studio
  selection mechanism (`StudioContext.tsx`, v0.99.0).
- **Current Productions** -- derived from `resolveBooks()`
  (`BookStudio/bookProfile.ts`, v0.71.0) plus `Production` entities already
  in the loaded graph.
- **Recent Activity** -- derived client-side from `updated_at`/`created_at`
  fields already present on most authored/generated entities. No new
  endpoint; entities without a usable timestamp are simply omitted.

The one genuinely new piece is **Universe Health**: the old dashboard's
score was disconnected from the real 22-validator registry, and the
existing `GET /api/.../diagnostics` endpoint (`compiler_service`) only
reflects the *last manual compile* -- not suitable for a dashboard that
must load without triggering a compile.

## Reconciliation decision: new `GET /api/dashboard/health` endpoint

**Decision:** add one small, additive, read-only backend endpoint
(`app/routers/dashboard.py`, `app/services/dashboard_service.py`,
`app/models/dashboard.py`) that runs the same, unchanged
`create_default_canon_validators()` registry `canon_validation.py`'s
`validate_draft()` already uses for creator-flow drafts -- but against the
*whole current Canon* instead of one phantom draft entity.

This satisfies "no validator behavior changes": every diagnostic returned
is exactly what the real validators already produce. The endpoint only
aggregates:

- **By owning entity type** (via `diagnostic.location` matched against
  each entity's `source_path`) -- powers the "Character Appearance -- 10
  issues -- Review" style grouped cards (spec sections 5/13), instead of
  showing every individual finding.
- **By a coarse six-dimension label** (Canon / Relationships / Educational
  Integrity / Production Readiness / Coverage / Generation Readiness),
  derived from which validator *module* produced each diagnostic (a fixed
  mapping table in `dashboard_service.py`, e.g. `identity.py` ->
  "Canon", `relationships.py` -> "Relationships",
  `character_appearance.py` -> "Generation Readiness") -- powers the
  Universe Health breakdown (spec section 4).
- **Score** -- `max(0, 100 - (critical*8 + warning*3 + info*1))`, the same
  deduction weights the legacy client-side scorer used, so the number
  reads the same way to anyone used to the old one even though it now
  reflects every real validator instead of two field checks.

Verified against the real repository's current Canon: 80 diagnostics (0
critical, 80 warnings, 0 info), grouped into the same shape the spec's own
mockup describes (e.g. "Concepts -- 58 Issues", "Character Appearance --
11 Issues").

## Diagnostics separation

Per spec section 13, all *individual* findings moved off the Dashboard
entirely into a new **Universe Diagnostics** page
(`studios/UniverseDiagnosticsStudio/`, new `"diagnostics"` `StudioSection`
in `app/StudioRegistry.ts`, routed in `app/StudioRouter.tsx`). It reads the
same `GET /api/dashboard/health` response and renders the full diagnostic
list with group/severity filters. The Dashboard's Universe Health card
only ever shows grouped counts and a "Review" / "View Diagnostics"
deep-link into this page -- never a repeated warning card.

## Frontend architecture

- **`api/dashboard.ts`** -- thin fetch wrapper for the one new endpoint,
  mirroring `api/productionStudio.ts`'s conventions.
- **`studios/DashboardStudio/dashboardProfile.ts`** -- pure, side-effect-free
  derivation helpers (`buildProductionJourney`, `buildCurrentProductions`,
  `rankNextActions`, `buildRecentActivity`), same shape as
  `bookProfile.ts`/`productionProfile.ts`.
- **`studios/DashboardStudio/DashboardStudio.tsx`** -- rewritten from
  scratch off the legacy `engine`/`Numeria` layer onto `useStudio()` +
  `useAuth()` + `api/productionStudio.ts` + `api/dashboard.ts`. Fetches
  Production status/plan for the "active" Production (preferring
  `activeProductionId`, falling back to the first Production in the
  graph) up front; Universe Health is fetched independently in its own
  `useEffect`, not blocking the primary render (spec section 17's "loads
  within 500ms, lazy load diagnostics"). Every stage/card/action is a
  `<button>` that calls `setActiveSection()`/`selectEntity()`/
  `setActiveProductionId()` -- no dead cards (spec section 16).
- **`studios/UniverseDiagnosticsStudio/`** -- new, small, read-only page
  for the full findings list.

## Empty state

If the Canon has no `World`, `Character`, or `Book` entities at all, the
Dashboard renders the spec's guided empty state (World -> Character ->
Story -> Scene -> Artwork -> Book) instead of the production-command-center
layout, each step deep-linking into the relevant Studio.

## Accessibility

Every status uses both an icon-like glyph and a text `Badge` (never color
alone). The production-progress bar exposes `role="progressbar"` with
`aria-valuenow`/`aria-valuemin`/`aria-valuemax`. Every interactive card is
a native `<button>`, keyboard-navigable by default.
