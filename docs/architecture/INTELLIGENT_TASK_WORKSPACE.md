# Intelligent Task Workspace (v7.5.0)

## What this is

The v7.5.0 PRD, "Intelligent Task Workspace," asked for "Continue" to
stop meaning "open a Studio" and start meaning "open a dedicated
workspace for this one task." Its own framing: "Studios are
implementation details. Tasks are the user experience." A creator
clicking Continue should land somewhere that answers "Where am I?
What am I doing? How much remains?" with the Producer visible
throughout, context already loaded, and exactly three nav controls
(Continue / Back to Producer / Advanced) — never raw Studio
navigation.

This release re-read what already existed before writing anything
new. `resolveWorkflow(entity, entities)` (`src/workflow/types.ts`,
v4.29.0) is a generic dispatch façade — self-registered
`WorkflowResolver`s (`heroWorkflow.ts`, `bookWorkflow.ts`) already
compute a real `title`/`reason`/`milestones`/`deepLink`/`complete` for
any Character or Book, the same source Front Door's own Producer card
(v7.3.0/v7.4.0) already reads from. `StudioRouter`
(`app/StudioRouter.tsx`) is a pure `activeSection` → Studio-component
switch, self-sufficient enough to mount inside any outer chrome
without rebuilding a single Studio's internal tool. And the v1.14.1
`ContextPanel` (`components/contextPanel/ContextPanel.tsx`) is
already exactly the PRD's "collapsed by default" Context Panel — its
own default state is `"hidden"`, and its Status/Metadata/Related
Assets/Developer sections already surface Current
Production/Character/Book from real `selectedEntity`/`neighborData`,
with zero new code needed to reuse it verbatim.

## What shipped

### `taskContext.ts` — the task's own data layer

`apps/studio/frontend/src/intelligence/TaskWorkspace/taskContext.ts`.
One pure function, `resolveTaskContext(entity, entities, section)`,
wrapping `resolveWorkflow()`: when the focused entity has a
registered resolver, it returns the real title/reason/milestones,
plus new step arithmetic (`stepIndex`/`stepTotal`, "Task N of M")
computed from the milestone list's own done-count — never a
fabricated percentage. When no resolver applies (an Artwork or
VoiceTake opened directly, kinds with no registered
`WorkflowResolver` this release), it falls back to the target
Studio's own registry title (`getStudio(section)?.title`) with empty
step/reason fields — an honest omission, not a guess.

(Named `taskContext.ts`, not `taskWorkspace.ts` — the latter would
differ from the component file `TaskWorkspace.tsx` only in casing,
which broke the build the first time; see Verification below.)

### `TaskWorkspace.tsx` + `.css` — the shell

`apps/studio/frontend/src/intelligence/TaskWorkspace/TaskWorkspace.tsx`.
A single shell mounted for every task kind:

- **Task Header** — entity name + "Task N of M" (when real milestone
  data exists) + the task's natural-language title (already
  vocabulary-clean: "Create Vector's portrait," "Write Vector's next
  story," never "Stage 3 / Resolver: hero.portrait").
- **Producer strip** — persistent, never disappears while a task is
  open (unlike a Studio's own chrome). Renders the recommendation's
  own `reason` field as the "why" — no fabricated causal story beyond
  what the resolver actually computed.
- **Working Area** — mounts `<StudioRouter activeSection={section}>`
  verbatim, the exact same component every full Studio page already
  renders through. This release does not rebuild expression
  selection, voice preview, story editing, or illustration approval
  — it re-hosts the same tool inside lighter chrome.
- **Context Panel** — the real v1.14.1 `ContextPanel`, mounted as-is
  (`productionFocus={null}`, `isProductionFocused={false}`, since a
  Task Workspace isn't Production-scoped the way Production Studio
  is). Its own default-hidden state already satisfies "collapsed by
  default" with zero new code.
- **Advanced** — a small disclosure (hidden by default) showing the
  real Canon id/type, the recommendation's milestone list with real
  detail counts, and its `actionId` — plus two links out to the
  existing Generation Providers and Diagnostics Studios for the
  PRD's "Generation provider"/"Diagnostics" asks. "Agent logs" and
  "Versions" are declined this release (see Declined, below).
- **Nav footer** — exactly three controls: Back to Producer, Advanced,
  Continue.

### Continue Means Continue

`handleContinue()` re-resolves `resolveWorkflow(selectedEntity,
entities)` fresh on click — reactive on `entities`, so a save/
approve/publish action taken inside the Working Area is picked up
immediately, no new completion-tracking plumbing needed. When the
entity's real next step now points to a *different* section, Continue
follows it, staying inside the Task Workspace (`/task/<newSection>`)
— the creator never chooses a Studio. When there's nothing further to
auto-advance to for this one entity (the common case — most tasks
don't chain to a different Studio for the same entity), Continue hands
back to the Producer (`/`), whose own Continue Creating list is the
real cross-entity "what's next" ranking, not a guess made here. "Back
to Producer" always exits directly, regardless.

### Routing

`apps/studio/frontend/src/app/router.ts`: new `{view: "task"; section:
StudioSection}` route, resolving `/task/<section>` — checked before
the generic `/<section>` match so it can never collide with a literal
Studio path. Entity focus is carried the same way every other route
in this app carries it: `selectEntity()` before `navigate()`, never an
id in the URL (unchanged convention, documented in this file's own
docstring since v2.6.1). `apps/studio/frontend/src/app/AppRouter.tsx`
gained one new render branch for `route.view === "task"`.

`apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx`:
`goTo()` (which navigated straight to `/<section>`, full Studio
chrome) is replaced by `goToTask()`, which navigates to
`/task/<section>` instead. Every Continue action on the Front Door —
the Producer card's Continue button, each Continue Creating card, the
readiness panel's Publish button, and search-result Continue/View
buttons — now opens the Task Workspace.

## Verification performed

- `npx tsc -b --force` in `apps/studio/frontend`: clean, zero errors.
  One real build bug caught and fixed during this pass: the resolver
  module was first named `taskWorkspace.ts` (lowercase `w`) inside a
  `TaskWorkspace/` directory alongside `TaskWorkspace.tsx` — on this
  filesystem's case-insensitive resolution, TypeScript treated
  `./TaskWorkspace` and `./taskWorkspace` as the same file under two
  casings and refused to build (`TS1149`). Renamed to
  `taskContext.ts`, matching this codebase's own established
  convention of giving a component's data module a distinct name
  (`intentResolver.ts` next to `FrontDoor.tsx`, not `frontDoor.ts`).
- CSS brace-balance (25 open / 25 close) and full `className`
  cross-reference between `TaskWorkspace.tsx` and `TaskWorkspace.css`
  — every class used is defined, nothing orphaned.
- Corrected two invented CSS custom properties
  (`--numeria-canvas`, `--numeria-surface-subtle`) that don't exist
  in `tokens.css` to the real tokens (`--numeria-surface-soft`,
  `--numeria-surface-silver`) — caught by cross-checking against
  `tokens.css` directly rather than trusting the fallback values in
  `var(..., #hex)` to mask the gap.
- Real-data trace against the live `knowledge/` Canon: Vector
  (`NUM-CHR-000012`) has a real published portrait
  (`NUM-ARTTAKE-000077`, `published: true`, pointing to the
  portrait-slot `NUM-ARTWORK-000017`) and appears in 16 real Scene
  entities — confirming `resolveHeroWorkflow(Vector, entities)`
  returns its terminal, `complete: true` recommendation ("Write
  Vector's next story," milestones all done). Traced the full click
  path: Continue → `goToTask("stories", "NUM-CHR-000012")` →
  `selectEntity` + `navigate("/task/stories")` → `resolveRoute()` →
  `{view: "task", section: "stories"}` → `<TaskWorkspace
  section="stories">` → `resolveTaskContext(Vector, entities,
  "stories")` renders "Task 3 of 3 · Write Vector's next story" with
  the real reason line, mounts `<StoryStudio>` unchanged in the
  Working Area → clicking Continue re-resolves the same terminal
  recommendation (`deepLink.section === "stories" === section`) and
  correctly falls back to returning to the Producer.

## Declined (and why)

- **Rewiring every in-Studio "Continue" card project-wide.**
  `WhatsNextCard`/`ProductionMissionCard` instances mounted inside
  Character Studio, Book Studio, Animation Studio, and others still
  open their target Studio directly, unchanged. Rewiring those would
  mean auditing every mount point for a "workspace inside a
  workspace" nesting question (a Task Workspace opened from *inside*
  Character Studio's own WhatsNextCard still needs a coherent "Back
  to Producer" exit that doesn't just re-enter the same Studio) — real
  design and implementation work this release doesn't do. Front
  Door's Continue actions are the one surface the PRD's "Continue
  Means Continue" flow (Front Door → Producer → Task Workspace →
  Producer) actually describes end to end, so it's the one wired.
- **"Create Expressions"-level step granularity.** The PRD's own
  worked example names specific steps ("expressions," "voice") this
  release's step count can't literally produce — `resolveWorkflow()`'s
  milestone lists are coarser (3 for Character: portrait/voice/story;
  varies for Book) than the richer 11-step
  `characterProductionLadder.ts`, which needs a deep
  CharacterStudio-local computation chain
  (`neighborData`/`bonds`/`storyAppearances`/`artworks`/
  `voiceProfile`/`animationCompleteness` → `computeReadiness()`) not
  reusable generically from a cross-Studio surface without
  duplicating that chain — the same conclusion v7.4.0's front door
  reached for the same reason, and still true here.
- **Agent logs / Versions in Advanced.** No per-task log or version
  history data source exists generically across entity kinds this
  release computes from — the v7.2.0 Agent Foundation's own
  observability view is a CLI/developer surface, not per-task
  consumer data. Advanced links out to the real Generation Providers
  and Diagnostics Studios instead of fabricating inline panels for
  data that isn't tracked per-task.
- **A bespoke "mark task complete" action.** No new backend call, no
  new state field. Completion detection is entirely a side effect of
  re-resolving `resolveWorkflow()` reactively — real mechanical
  actions (save/approve/publish) already exist inside each Studio's
  own UI, unchanged; this release only reads their effect on the next
  render.

## Files changed

- `apps/studio/frontend/src/intelligence/TaskWorkspace/taskContext.ts` (new)
- `apps/studio/frontend/src/intelligence/TaskWorkspace/TaskWorkspace.tsx` (new)
- `apps/studio/frontend/src/intelligence/TaskWorkspace/TaskWorkspace.css` (new)
- `apps/studio/frontend/src/intelligence/TaskWorkspace/index.ts` (new)
- `apps/studio/frontend/src/app/router.ts` (edited — new `{view: "task"}` route)
- `apps/studio/frontend/src/app/AppRouter.tsx` (edited — new `task` render branch)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx`
  (edited — `goTo()` → `goToTask()`, every Continue action now opens
  the Task Workspace)
- `docs/architecture/INTELLIGENT_TASK_WORKSPACE.md` (new, this file)
