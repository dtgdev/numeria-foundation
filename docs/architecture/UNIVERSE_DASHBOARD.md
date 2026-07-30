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


## v1.10.1 -- "Dashboard Accuracy and Visual Polish"

### Why

v1.10.0's architecture landed well ("this is starting to feel like a
production pipeline"), but user testing against the real, current
Foundation surfaced nine trust-eroding inaccuracies and gaps: a stale
shell heading ("Canon Explorer" instead of "Universe Dashboard"), a
single "100% Complete" number that hid an unfinished pipeline behind a
finished Book, a "Continue Production" CTA that always opened the same
generic view regardless of what was actually blocking, a Universe
Health score that could read "0/100 Critical" next to a correctly-read
"0 Critical" count, a visually sparse hero with no imagery, a flat
Production Journey grid that didn't read as a pipeline, an empty
"Recent Activity" despite dozens of real events existing, and
Current Production rows with a status label but no action.

### 1. Shell heading

Root cause: `StudioShell.tsx`'s header was a hand-maintained ternary
covering 5 of ~20 `StudioSection`s; every unhandled section (including
`"dashboard"`) silently fell through to `"canon"`'s own "Canon
Explorer" label. Replaced with `shellHeading()`, which looks up
`getStudio(id).title` from the single `StudioRegistry` source of
truth, with a small `SHELL_HEADING_OVERRIDES` map only for the
handful of sections whose shell copy deliberately differs from their
nav title (e.g. "canon" itself legitimately keeps "Canon Explorer").
`dashboard`'s registry title is `"Universe Dashboard"`. This also
fixes the same latent mislabeling for every other previously-unhandled
section (Production, Diagnostics, Books, Reel, Animation, ...), not
just Dashboard.

### 2. Book Production vs. Full Production

`resolveBookCompletion()` (new, `dashboardProfile.ts`) computes "is
this Book finished" -- reuses the identical ready-page predicate
`buildCurrentProductions` already applies per page, so the two numbers
can't drift apart. `computeJourneyCompletion()` (new) computes "is the
*whole* 9-stage pipeline finished" by counting `ready`/`published`
stages in the already-built `journey` array. The hero now shows both,
labeled, instead of one ambiguous "% Complete". Verified against real
data: Book 1 (Detective Derivative) is 100% Book Production (6/6
pages ready) while Full Production sits far lower since World/Story/
Scenes/Animation/Short Video aren't governed by a Production yet --
exactly the "100%-composed Book inside an unfinished pipeline" case
reported.

### 3. Continue Production CTA

`resolveActionSection()` (new) maps the highest-priority Recommended
Action to a `StudioSection` via keyword matching (`STAGE_KEYWORDS` --
the same technique `rankNextActions` already used for priority
ordering, just reused to answer *which* stage an action is about). The
hero CTA now opens that section and shows the action's own label as a
subtext, instead of always opening Production Studio's landing view.
Falls back to Production Studio only when no action matches, and
disappears (rather than staying present-but-generic) when there's
truly nothing to continue and no Book yet exists.

### 4. Universe Health score/label

Root cause (backend, `dashboard_service.py`): the v1.10.0 formula
(`100 - (critical*8 + warning*3 + info*1)`, uncapped) let warning
volume alone collapse the score to 0 -- verified against the real
repo: 0 critical, 80 warnings produced a literal 0/100, immediately
contradicted by the health-count row correctly reading "0 Critical."
Fixed by capping each severity band's *total* deduction independent of
finding count (critical cap 60, warning cap 30, info cap 10) --
warnings now express "needs attention," never "critical," and never
alone zero the score. Re-verified against the same real repo state:
score is now 72/100. Frontend `healthLabel()`/`healthTone()` also
became critical-count-aware: "Critical" is only ever shown when
`critical_count > 0`, never purely from a low score.

### 5. Hero imagery

`resolveHeroArtwork()` (new) walks Book -> BookPage -> Scene ->
SceneArtwork -> published `ArtworkTake`, picking the most recently
generated published take across every page (Books have no dedicated
cover field in Canon) -- the same pointer chain `_resolve_scene_page_
context()` (backend) and `sceneStoryProfile.ts` (v1.11.0) already walk
for one Scene, just across the whole Book. Rendered via the existing
`mediaUrl("artwork-take", takeId)` helper. Verified: resolves to
`NUM-ARTTAKE-000031` / "Derivative Meets Delta" for Book 1, matching
the take the v1.9.1 publish-pointer fix already made canonical.

### 6. Connected Production Journey

`dashboard-journey-connected` (CSS-only) draws a through-line between
stages on desktop via a `::after` connector on each non-last `<li>`,
collapsing back to the original grid under the same breakpoint the
rest of the page already uses. `in_progress` now maps to a distinct
`"brand"` (blue) `BadgeTone`/glyph (`→`) instead of sharing `warning`
(amber) with `needs_review` -- five visually distinct states (green
check / blue arrow / amber warning / gray circle / red cross) instead
of three.

### 7. Recent Activity

Root cause: `buildRecentActivity` only read a *top-level*
`updated_at`/`created_at`, which no entity in this Foundation's real,
hand-authored Canon has. Every `ArtworkTake`/`VoiceTake` instead
carries its real timestamp nested at `generation.requested_at` (set by
the generation pipeline itself). Fixed to read the nested field and
pick a verb from the take's own current state (published beats
approved beats generated), matching the spec's own "Published Scene
Illustration Take 000031" style example. Verified against the real
repo: 8 activity entries now populate (previously 0), correctly
ordered newest-first.

### 8. Current Production row actions

Every `CurrentProductionCard` now carries a `primaryAction` (`Start
Composition` / `Continue Composition` / `Compile Book`, each routed to
the right Studio) alongside its existing status badge, rendered as a
second button in the row instead of leaving the row a dead status
summary.

### 9. Consistent status wording

Directly addressed by items 1, 2, 4, and 6 above. Additionally,
`buildProductionJourney()` now accepts the fetched `ProductionPlan`
and cross-checks each `ready`/`published` stage against any *blocking*
Recommended Action that plainly targets the same stage (by the same
keyword technique as item 3); a match visibly downgrades that stage to
`needs_review` with the action's own label as its detail. This
directly fixes the reported "Animation: Ready" next to "resolve
missing music warning" contradiction without changing either backend
resolver's own logic -- verified with a synthetic
`ProductionStatus`/`ProductionPlan` pair reproducing exactly that
scenario.

### Verification

- `npx tsc -b --force` across the frontend: clean, zero errors.
- Backend: real validator sweep via the same fake-module injection
  pattern used for v1.10.0 (fastapi/pydantic unavailable in this
  sandbox) -- confirmed score 72/100 against the real repo's current
  80 warnings / 0 critical / 0 info.
- Frontend logic: `dashboardProfile.ts` transpiled standalone and
  exercised directly against a JSON snapshot of the real repo's Book/
  BookPage/Scene/SceneArtwork/ArtworkTake/VoiceTake entities --
  `resolveBookCompletion` (100%), `resolveHeroArtwork` (resolves Take
  31), `buildRecentActivity` (8 real entries, correct verbs/ordering),
  `computeJourneyCompletion`, and the stage-vs-action reconciliation
  (synthetic Animation/music scenario) all verified against real or
  realistic data.
