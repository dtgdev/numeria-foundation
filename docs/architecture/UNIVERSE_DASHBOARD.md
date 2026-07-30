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

## v1.12.0 -- "Creative Dashboard Experience"

### Version-number note

The spec that drove this release was titled "v1.11.0 -- Creative Dashboard
Experience," but `v1.11.0` had already been used earlier in this project
for an unrelated release (the Scene Illustration Storytelling Pass to
`ArtworkGenerationPanel`). This release ships the Creative Dashboard
Experience spec's content under **v1.12.0** instead, to avoid a version
collision. No functional content was changed because of the renumbering.

### Why

The v1.10.0/v1.10.1 Dashboard answered "what am I building / how far
along / what's next" but still looked and read like a production status
board -- correct, but plain. The spec asked for a "Creative Operating
System" feel (closer to a creative tool's home screen than a Jira board):
a cinematic hero, creative/character spotlights, richer visual sections
(readiness bars instead of bare percentages, a real artwork gallery, a
character carousel), and a small amount of delight (a completion
celebration banner). This release adds those on top of the accurate,
real-data foundation v1.10.0/v1.10.1 already built -- no scoring or
status-computation logic changed.

### What shipped

All of the following are pure, real-data-derived additions to
`dashboardProfile.ts` (extended from ~617 to ~1067 lines) and new
JSX/CSS in `DashboardStudio.tsx`/`.css`. Same "no new endpoint, the graph
already has it" pattern as every prior dashboard release -- everything
below reads from the `entities` array `useStudio()` already loads, plus
the existing Production Studio `status`/`plan` responses.

- **Cinematic Hero Banner** -- the hero's background is now the most
  recently published scene illustration (falling back through published
  Artwork/Character art), rendered full-bleed behind a dark gradient
  scrim, with large white type over it. When no published art exists
  anywhere yet, the hero falls back to the plain surface card it always
  had (rather than compositing over nothing).
- **Creative Spotlight** -- `resolveCreativeSpotlight()` picks the scene
  most likely to be "what the creator is working on right now" (the most
  recent scene with a draft-but-unpublished take, falling back to the
  most recently published scene), and surfaces its thumbnail, educational
  goal (reusing `resolveSceneCreativeContext` from v1.11.0's
  `sceneStoryProfile.ts`), and character list with a "Continue Scene"
  action.
- **Character Spotlight ("Character of the Day")** --
  `resolveCharacterSpotlight()` picks a character deterministically from
  a day-number seed (so it's stable within a day, rotates daily, and
  needs no persistence), and shows real relationship/scene-appearance
  counts plus a portrait when one exists.
- **Production Readiness bars** -- `resolveProductionReadinessBars()`
  renders the Book/Animation/Short-Video stages of the same reconciled
  Production Journey (v1.10.1) as filled progress bars instead of only a
  status badge, so "70% there, blocked on X" is visible at a glance.
- **Upcoming Milestones** -- `buildUpcomingMilestones()` lists the
  Production Plan's `available_actions` (the next concrete, unblocked
  steps) as a milestone list. No fabricated ETA/date is shown -- the spec
  asked for one, but nothing in the Canon or Production models tracks a
  target date for an action, so inventing one would be presenting a guess
  as data. This is a deliberate scope cut, not an oversight.
- **Universe Statistics** -- `buildUniverseStatistics()` renders 8
  clickable count tiles (Characters, Stories, Scenes, Books,
  Illustrations, Voice Lines, Animations, Shorts), each routing to its
  Studio. "Stories" aliases to the Book count, since this Foundation has
  no separate Story entity type -- a Book *is* its story container.
- **Recent Artwork gallery** -- `buildRecentArtworkGallery()` renders the
  12 most recently requested `ArtworkTake`s as a thumbnail grid with a
  status badge (Published/Approved/Rejected/Draft).
- **Character Carousel** -- `buildCharacterCarousel()` renders every
  Character as a horizontally-scrolling portrait row (falling back to an
  initial-letter placeholder when no published take exists yet).
- **Educational Progress** -- `buildEducationalProgress()` shows real
  Concept/Lesson/Activity/Assessment counts. The spec's "per-concept
  coverage status" sub-detail was not built -- the Concept Canon doesn't
  track a coverage/mastery field, so this stayed at the aggregate-count
  level truthfully representable from real data.
- **Creative Insights** -- `buildCreativeInsights()` is explicitly
  rule-based, not AI-generated (the spec's "AI-powered" framing is
  presentational only): top-2 characters by scene-appearance count,
  books that are 100% ready for publishing. Framed as recommendations
  ("Delta appears in 18 scenes") rather than diagnostics, capped to 6.
- **Celebration Moments** -- a small CSS-only banner (no external
  confetti library) that appears when a Book reaches 100% completion.
  Respects `prefers-reduced-motion`.
- **Production Journey polish** -- the `in_progress`/blue stage glyph now
  has a subtle pulse animation (also respecting `prefers-reduced-motion`).
- **Empty state polish** -- the "Welcome to Numeria" first-run card now
  sits on the same soft radial-gradient wash used behind the rest of the
  dashboard, per the spec's "never show an empty white card" rule,
  instead of a flat white surface.

### Explicitly deferred (with rationale)

The spec's 25 sections included several that would require substantial
new architecture with no real content to back them yet in this
Foundation. These were deliberately scoped out rather than shipped as
shallow/fake versions:

- **Universe Map** (interactive/zoomable world view) and **Story Map**
  (visual scene-to-scene graph) -- both are net-new visualization
  components with real design effort; v0.72.0's existing Story
  Visualization (Timeline/Graph/Play in Story Studio) already covers the
  graph use case reasonably well, so duplicating a lighter version on the
  dashboard wasn't judged worth the cost yet.
- **AI Creative Assistant chat panel** -- the spec itself frames this as
  "future-ready," not required for this pass; a real chat panel needs a
  backend conversational endpoint this release doesn't have reason to
  build yet.
- **Production Calendar** -- no Canon or Production data currently
  carries scheduled/target dates (see the Milestones ETA note above);
  a calendar view has nothing real to plot.
- **Creator Journal** (free-text notes) -- needs new persistence (a
  write-capable notes store) that doesn't exist; out of scope for a
  read-mostly dashboard pass.
- **Full accessibility/performance instrumentation** (spec sections 24
  and 25) -- reduced-motion is honored for the two new animations added
  here (journey pulse, celebration banner); a full audit (keyboard nav
  sweep, high-contrast mode, lazy-loading/virtualization budget testing)
  was not run as part of this pass.

### Verification

- `npx tsc -b --force` across the whole frontend project -- clean, zero
  errors, both after the `dashboardProfile.ts` helper additions and again
  after the final `DashboardStudio.tsx` JSX wiring.
- Real-data smoke check: `dashboardProfile.ts` (plus its
  `sceneStoryProfile.ts` dependency) transpiled standalone and exercised
  via `node` against a real entity snapshot built by parsing every
  `knowledge/**/entity.yaml` file directly (1,169 entities). Confirmed
  against the live repository: `buildUniverseStatistics` returns the
  real counts (19 characters, 4 books/stories, 18 scenes, 12 published
  illustrations, 25 voice lines, 2 animations, 1 short); `buildEducationalProgress`
  returns 89 concepts/4 lessons/1 activity/1 assessment;
  `resolveCreativeSpotlight` and `resolveCharacterSpotlight` both resolve
  to real, currently-existing scenes/characters with correct thumbnail
  take IDs; `buildCreativeInsights` produces real sentences ("Delta
  appears in 18 scenes," "The Adventures of Detective Derivative is fully
  composed and ready for publishing") from the live graph, not
  placeholders.
