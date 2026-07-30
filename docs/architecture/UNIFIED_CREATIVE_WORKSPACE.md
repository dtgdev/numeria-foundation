# Unified Creative Workspace (v1.14.0)

## Why

v1.13.0 gave the Dashboard a Project Navigator and a global breadcrumb,
but both were still bolted onto one Studio rather than the shell
itself. The spec's core ask for this release is architectural, not
additive: "the Project Navigator becomes persistent across ALL
Studios," a "Production Sidebar" is "always visible," and every Studio
adopts a shared `WorkspaceShell` where "only the Primary Workspace
changes between Studios." Per the spec's own Non-Goals, this release
adds no Canon entities, no schema changes, no compiler behavior --
strictly a navigation and chrome layer over the existing graph, same
posture as v1.13.0.

## Scope: what "unified" means for this pass

The full spec names ten shared components and roughly twenty-five
distinct capabilities (Universal Inspector, Preview Mode, Workspace
Search, full Keyboard Navigation, Workspace Memory of UI chrome state,
per-Studio Workspace expansions for Character/Book/Artwork/Voice/
Animation, Cross-Studio Action relabeling across all ~22 Studios,
Publishing Preview). Against this Foundation's real dataset (1
Production, 4 Books, 18 Scenes) and the existing v1.13.0 Navigator/
ContextBanner infrastructure, this pass ships the pieces that make the
Navigator and status chrome genuinely global -- the part of the spec
that changes where a creator can *see* things from -- and defers the
pieces that are either large new subsystems (Workspace Search,
Keyboard Navigation, Preview Mode, Publishing Preview) or would mean
touching all ~22 Studios individually for marginal real-data payoff
(per-Studio Workspace expansions beyond Scene, full Cross-Studio Action
relabeling, full Universal Inspector unification).

### Shipped

- **Persistent Navigator** -- `NavigatorRail`, mounted once in
  `StudioShell`, renders on every Studio (not just Dashboard).
  Collapsible so it doesn't dominate a Studio's canvas; includes a
  Book picker so switching context doesn't require going back to the
  Dashboard first.
- **Persistent Production Sidebar** -- `ProductionSidebar`, mounted
  once in `StudioInspector` (the shell's existing global right rail),
  renders on every Studio. Self-contained via `useStudio()`, same
  pattern as `ContextBanner` (v1.13.0).
- **Contextual Activity Timeline** -- `ActivityTimeline`, mounted
  alongside `ProductionSidebar`, shows the current Book/Scene's own
  recent activity (a new `workspaceProfile.resolveActivityTimeline()`
  scope filter over the existing `dashboardProfile.buildRecentActivity()`
  classification) -- deliberately a *different*, narrower feed than
  Dashboard's own unfiltered "Recent Creative Activity" section.
- **Live Dependency Panel** -- `DependencyPanel`, a shared,
  presentational "Depends On" / "Used By" component generalized from
  Scene Planning Studio's own v1.13.0 "Used By" chip list. Wired into
  Scene Planning Studio; supports "Depends On" in its props but no
  Studio wires that side yet (see Deferred).
- **Continue Card** -- `ContinueCard`, the Dashboard's v1.13.0 Smart
  Continue CTA extracted into a shared, reusable, presentational
  component (spec's named `ContinueCard`).
- **Wider shell grid** -- `StudioShell`'s CSS grid gained a fourth
  track (`--numeria-navigator-width`) for the new rail, alongside the
  existing sidebar/canvas/inspector tracks.

### Deferred (explicitly out of scope for this pass)

- **Universal Inspector** -- unifying every Studio's own local
  inspector column into one shared component. `StudioInspector` is
  already the shell's global right rail and now hosts
  `ProductionSidebar`/`ActivityTimeline`, but Studios like Scene
  Planning Studio still render their own additional inspector content
  inside their own layout. Collapsing that duplication is a
  per-Studio migration, not a new component.
- **Preview Mode / Publishing Preview** -- no live preview surface
  exists yet for any production object; building one is new
  architecture, not a chrome change.
- **Workspace Search** -- a cross-Studio search index/UI is new
  infrastructure with no existing partial implementation to extend.
- **Keyboard Navigation** -- deferred with the rest of the input-
  layer work; the Navigator/Sidebar/Timeline are click-driven only for
  now.
- **Workspace Memory of UI chrome** (Navigator expansion state,
  Inspector width, selected tab, Preview Mode, per-project) -- only
  `activeBookId`/`activeSceneId` persist (v1.13.0's existing
  `localStorage` keys); collapse state, width, and tab selection reset
  each session.
- **Per-Studio Workspace expansions** beyond Scene (Character/Book/
  Artwork/Voice/Animation "Workspace" sections) -- Scene Planning
  Studio already had a Scene Workspace card from v1.13.0; the other
  four Studios don't yet have an equivalent.
- **Cross-Studio Action relabeling** across all ~22 Studios -- only
  `ContinueCard`'s own routing logic (already task-oriented since
  v1.13.0) reflects this idea; other Studios' buttons are unchanged.
- **"Depends On" wiring** -- `DependencyPanel` supports it, but no
  resolver yet turns a ScenePlan's own governed inputs (Scene,
  Characters, Location) into `DependencyRef[]`.

## What shipped, in detail

**`shared/workspace/workspaceProfile.ts`** (new) -- one pure helper,
`resolveActivityTimeline(entities, { bookId, sceneId }, limit)`, which
scopes `dashboardProfile.buildRecentActivity()`'s existing
classification/sorting to one Book (or, narrower, one Scene) by
re-walking `bookProfile.resolveBooks()`'s already-resolved Scene ->
SceneArtwork -> ArtworkTake / BookPage -> Narration dependency graph
and filtering the global activity feed down to just those entity ids.
No new resolution logic -- this module exists only because no existing
helper scoped activity to a workspace instead of showing it globally.

**`components/workspace/`** (new directory) -- four shared,
self-contained components, matching the spec's named
`ProductionSidebar` / `DependencyPanel` / `ActivityTimeline` /
`ContinueCard`:

- `ProductionSidebar.tsx` -- Illustration/Voice/Book rows when a Scene
  is active, or a Scenes rollup when only a Book is active, plus
  Animation/Short Video rows whenever a Book timeline resolves. Reuses
  `navigatorProfile.resolveSceneWorkspace()`/`buildBookTimeline()`
  directly -- no new status computation.
- `DependencyPanel.tsx` -- presentational `{ dependsOn?, usedBy? }`
  chip lists; callers supply already-resolved `DependencyRef[]`.
- `ActivityTimeline.tsx` -- renders `workspaceProfile.resolveActivityTimeline()`'s
  output; renders nothing when there's no active Book or no activity
  in scope, rather than silently falling back to the global feed.
- `ContinueCard.tsx` -- presentational; the caller (Dashboard) still
  owns the `SmartContinue`/`ProductionPlan` data fetch, since
  duplicating that fetch inside a globally-mounted component would add
  a redundant network call per Studio.
- `NavigatorRail.tsx` -- wraps the existing v1.13.0 `NavigatorPanel` in
  a collapsible rail with a Book picker; falls back to the first Book
  when no `activeBookId` is set yet, so the rail is useful from a cold
  start.

**Mount points** -- `StudioShell.tsx` now renders `<NavigatorRail />`
between the left nav and the workspace canvas (new fourth CSS grid
track). `StudioInspector.tsx` now renders `<ProductionSidebar />` and
`<ActivityTimeline />` inside `.studio-inspector-content`, above
whatever Studio-specific content follows. Both are single global
mounts, not threaded into any of the ~22 individual Studios --
the same pattern `ContextBanner` established in v1.13.0.

**`DashboardStudio.tsx`** -- the inline Smart Continue CTA button is
now `<ContinueCard smartContinue={...} fallbackAvailable={...}
onContinue={...} onFallback={...} />`; identical routing behavior,
now reusable.

**`ScenePlanningStudio.tsx`** -- the inline "Used By" chip list inside
the Scene Workspace card is now `<DependencyPanel usedBy={sceneWorkspace.usedBy}
/>`; identical click-to-open behavior (both call the same
`setActiveSection`/`selectEntity` pair the inline version used).

## Verification

- `npx tsc -b --force` -- clean across the whole frontend project
  after every new file and every edited mount point.
- Real-data check: walked the live Canon's `BookPage` entities for
  `NUM-BOOK-000001` and confirmed `resolveActivityTimeline()`'s
  dependency-id filtering logic reads the same resolved
  `dependencies.scene` / `dependencies.artworkTake` /
  `dependencies.narration` fields `bookProfile.resolveBooks()`
  actually populates (artwork resolution goes through
  `SceneArtwork.published_take`, not a raw `BookPage.artwork_take`
  field -- confirmed the helper reads the resolved pointer, not the
  raw YAML shape).
- No backend changes in this release, so no backend regression suite
  applies; Validator baseline is unchanged (no new validators, no new
  entity types).
- `vite build`'s bundling step could not be exercised in this sandbox
  (missing native `@rolldown/binding-linux-arm64-gnu` optional
  dependency, a pre-existing environment limitation unrelated to this
  release's code) -- `tsc -b --force`, this project's standard
  verification gate for every prior frontend release, is clean.

## Backward compatibility

No Canon, entity, validator, or compiler changes. No existing route,
deep link, or `StudioSection` value changed. The Navigator/Production
Sidebar/Activity Timeline all render `null` when there's no active
Book/Scene context, so a Studio opened cold (no Book ever selected)
looks exactly as before, modulo the (now-visible-everywhere, previously
Dashboard-only) Navigator rail itself.
