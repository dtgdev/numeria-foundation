# Project Navigator & Workflow Continuity (v1.13.0)

## Why

Prior to this release, Numeria Studio was a collection of ~22
independent Studios linked only by a shared left-rail nav. Moving from
"draft a Scene" to "check its Voice status" to "see it in the Book"
meant re-selecting the same Book, then the same Scene, in three
separate places, with no memory between visits. The spec's own framing
captures the gap precisely: today the creator thinks "which Studio do
I open?"; after this release they should think "continue my project."

Per the spec's Backward Compatibility section, this release changes
**presentation and orchestration only**: no Canon changes, no entity
schema changes, no validator changes, no compilation changes. The
Navigator is a layer over the existing Canon graph, not a new source
of truth.

## Vocabulary reconciliation

The spec's language doesn't map 1:1 onto this Foundation's real Canon,
so every place the spec says "Project" or "Chapter" this release
substitutes the real concept it actually means:

- **Spec "Project"** (one creative production, e.g. "Detective
  Derivative") -> this Foundation's **Book**. This Foundation's own
  `Project` entity type (v0.78.0/v0.80.0, Workspace/Project) is a
  different concept: an organizational folder that can reference
  *several* Books via `PROJECT_REFERENCES`, not "one production." Using
  it as the Navigator's key would have meant one Navigator per folder
  spanning unrelated Books -- not what the spec's mockups show.
- **Spec "Chapter"** (a grouping level between Project and Scene) ->
  does not exist as a separate concept. A Book's Story *is* its Scene
  sequence (`bookProfile.ts`'s own long-standing framing, v0.63.0/
  v0.71.0). The Navigator tree is therefore `Book -> Scenes ->
  Animation -> Short Video`, two levels, not three.

This reconciliation is why every new helper in `navigatorProfile.ts`
is keyed on `bookId`/`sceneId`, and why `StudioContext`'s new state is
called `activeBookId`/`activeSceneId` rather than `activeProjectId`
(which was already taken by the real `Project` entity concept).

## What shipped

**`shared/navigator/navigatorProfile.ts`** (new) -- pure, side-effect-free
helpers, the same shape as every other Studio's own `*Profile.ts`
(`bookProfile.ts`, `dashboardProfile.ts`, `sceneStoryProfile.ts`,
`productionProfile.ts`): no new endpoint, everything derived from
`entities: CanonEntity[]` (already loaded via `useStudio()`) plus
already-fetched `ProductionPlan` objects.

- `buildBookTimeline(entities, bookId)` -- the spec's Project Navigator
  tree (`Book -> Scenes -> Animation -> Short Video`) for one Book.
  Scene status reuses `bookProfile.resolveBooks()`'s existing Scene ->
  SceneArtwork -> ArtworkTake / BookPage -> Narration walk; Animation
  and Short Video status come from whether a `Reel` (pointing at this
  Book) and an `AnimationDirection` (pointing at that Reel) exist.
- `resolveBookOptions(entities)` -- every Book, for the "choose a Book"
  picker shown before any context is set.
- `resolveSmartContinue(entities, plan, timeline)` -- upgrades
  `dashboardProfile.rankNextActions()`'s existing top pick with a
  *named* target ("Continue -> Scene 4 -> Generate Illustration"
  instead of "Continue Production"), by substring-matching a Scene/
  Character/Book name inside the action's own diagnostic text, falling
  back to the first not-yet-ready Scene in the timeline, then to the
  stage's own label.
- `resolveSceneWorkspace(entities, sceneId)` -- the spec's Scene
  Workspace: Artwork/Voice/Animation/Book status for one Scene,
  Previous/Next Scene ids (from the owning Book's timeline order), and
  a "Used By" dependency list (spec's "what depends on me?" --
  currently the owning Book page and, if attached, the Book's
  Animation).
- `resolveBreadcrumbs(params)` -- builds a `Dashboard > Book > Scene`
  trail from whatever context is currently known; consumed by
  `ContextBanner`.

**`state/StudioContext.tsx`** (extended) -- `activeBookId`/
`setActiveBookId`/`activeSceneId`/`setActiveSceneId`, following the
exact `activeProductionId` pattern already established there
(v0.99.0): `localStorage`-persisted, try/catch-wrapped so a private-
browsing or quota failure degrades to in-memory-only rather than
throwing. This is the spec's "Context Awareness... returning tomorrow,
automatically restores."

**`components/layout/ContextBanner/ContextBanner.tsx`** (new) -- a
single global mount point in `StudioShell.tsx`, shown on every Studio,
rendering a `Project > Book > Scene` breadcrumb trail (via
`resolveBreadcrumbs()`) with clear buttons and a Book picker when no
context is set yet. This folds the spec's separate "Context Banner"
and "Cross-Studio Breadcrumbs" sections into one component -- they
would otherwise have been near-duplicates.

**`shared/navigator/NavigatorPanel.tsx`** (new) -- the Project
Navigator tree itself, rendered on the Dashboard: collapsible Scenes
list with per-scene status glyphs (checkmark/arrow/warning/cross/
circle, matching `DashboardStudio.tsx`'s own established glyph
vocabulary), plus Animation and Short Video rows. Every row is
clickable and plants `activeBookId`/`activeSceneId` before navigating,
so the Context Banner picks up the new position immediately.

**`DashboardStudio.tsx`** (extended) -- the existing "Continue
Production" CTA now calls `resolveSmartContinue()` for the richer
"Continue -> Scene 4 -> Generate Illustration" wording (spec's "Smart
Continue"); the Recommended Next Actions list now routes each action
to its own resolved Studio section (`resolveActionSection()`, reusing
existing v1.10.0 logic) instead of always opening Production Studio;
`NavigatorPanel` is rendered between the hero and the Celebration
banner.

**`ScenePlanningStudio.tsx`** (extended) -- a "Scene Workspace" card in
the Inspector column: Artwork/Voice/Animation/Book status buttons
(each opens the relevant Studio), Previous/Next Scene navigation
(reusing this Studio's own already-fetched `StoryTimelineResponse`
entries, ordered by ScenePlan sequence -- more directly correct for
*this* Studio's own list than the Book's page order), and a "Used By"
dependency chip list. A `useEffect` plants `activeBookId`/
`activeSceneId` whenever a resolvable Scene comes into view, so simply
browsing Scene Planning Studio is enough to update the global context
-- the spec's "Remove Manual Context Switching."

## Explicitly deferred (with rationale)

The spec's full vision is considerably larger than what a single real,
finite dataset (4 Books, 18 Scenes, 1 Production) can meaningfully
exercise. The following were scoped out rather than built speculatively:

- **A persistent left-rail Navigator tree replacing `StudioNavigation`**
  -- too invasive across all ~22 Studios for uncertain payoff; a
  collapsible tree on the Dashboard (this release's `NavigatorPanel`)
  covers the same "see the whole Book at a glance" need with far less
  blast radius.
- **A formal Task Engine as a new persisted object model** -- the
  existing `ProductionAction` lists (`production.planner`, v0.86.0)
  already serve this purpose; a parallel persisted Task model would
  duplicate state with no reconciliation story.
- **A Notifications panel** -- no persisted read/unread state exists
  anywhere in this Foundation; building one is a real feature, not a
  navigation concern, and out of scope here.
- **Full cross-type Search Integration** -- a genuinely separate
  feature (indexing, ranking, a dedicated UI surface) rather than
  something the Navigator itself needs.
- **A dedicated Relationship Awareness sidebar** -- Character Studio's
  existing relationship galaxy (v0.58.0/v0.62.0) already covers this
  for Characters; a second, Navigator-specific version would compete
  with it rather than complement it.
- **AI Readiness formalization** -- the spec itself describes this as
  "future-ready," i.e. explicitly not required now.
- **A persistent Global Progress top banner across all Studios** --
  redundant with the Dashboard's existing Book/Full Production percent
  bars (v1.10.1); a second copy on every Studio adds chrome without
  new information.
- **A separate `BreadcrumbBar` component** -- folded into
  `ContextBanner` (see above) since the spec's two components would
  have been near-duplicates.
- **The spec's three proposed backend endpoints**
  (`GET /api/projects/{id}/navigator`, `GET /api/projects/{id}/continue`,
  `GET /api/scenes/{id}/workspace`) -- deliberately not built. Every
  capability they'd provide is already computable client-side from
  `entities` (already loaded once per session via `useStudio()`) plus
  already-fetched Production data. This continues the "no new endpoint,
  the graph already has it" convention every prior release in this
  series has followed since `bookProfile.ts`.

## Verification

- `npx tsc -b --force` across the whole `apps/studio/frontend` project:
  zero errors, run after every implementation step in this release
  (navigatorProfile.ts, ContextBanner, StudioContext extension,
  NavigatorPanel + DashboardStudio wiring, ScenePlanningStudio Scene
  Workspace panel).
- Real-data check against this Foundation's actual `knowledge/**/
  entity.yaml` (1,179 entities): confirmed 4 Books, 18 Scenes, 1 Reel,
  2 AnimationDirections, 6 BookPages. Only `NUM-BOOK-000001` ("The
  Adventures of Detective Derivative") has an attached Reel
  (`NUM-REEL-000001`), which in turn has 2 AnimationDirections
  attached -- confirming `buildBookTimeline()`'s Reel/AnimationDirection
  pointer-chasing logic (`book` on Reel, `reel` on AnimationDirection)
  resolves against real data exactly as designed: Book 1's Animation
  node reads "ready" / "Direction attached," Books 2-4 read "not
  started" / "No Reel yet." Scene status, Previous/Next ordering, and
  the Used By list all reuse `bookProfile.resolveBooks()`'s existing,
  already-proven-in-production Scene resolution walk rather than
  reimplementing it.

## Acceptance criteria check

- Project Navigator tree with per-scene status glyphs: shipped
  (`NavigatorPanel`, Dashboard).
- Context Banner on every Studio: shipped (`ContextBanner`, global
  mount in `StudioShell`).
- Persistent "current position" memory across sessions: shipped
  (`activeBookId`/`activeSceneId`, `localStorage`-backed).
- Smart Continue with a named target: shipped
  (`resolveSmartContinue()`, Dashboard CTA).
- Scene Workspace (Artwork/Voice/Animation/Book status + Previous/Next
  + dependencies): shipped (Scene Planning Studio Inspector).
- No Canon/schema/validator/compiler changes: confirmed -- every change
  in this release is under `apps/studio/frontend/`.
