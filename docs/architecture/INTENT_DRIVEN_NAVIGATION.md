# Intent-Driven Navigation & One-Click Production (v5.1.0)

## The gap this closes

The PRD's vision statement is direct: *"Creators should never navigate through
departments. They should simply continue creating. The application should
always know the next meaningful step and take them there automatically."*

That system already exists. The v4.28.0/v4.29.0 **Creative Workflow Engine**
(see `CREATIVE_WORKFLOW_ENGINE.md`) is a deterministic resolver contract --
`WorkflowRecommendation { actionId, title, reason, milestones, deepLink,
complete }` -- governed by four rules (Deterministic, Explainable, Executable,
Honest) that map almost exactly onto this PRD's own "Core Principle": *"Users
think in goals. Software thinks in implementation. Numeria should translate
one into the other."* Book Studio, Hero Forge, and Artwork Studio already run
ladders through it, rendered by the shared `WhatsNextCard` component.

So v5.1.0 is not a new navigation system. It is the closing of three concrete,
verified gaps in the one that already exists:

1. **Animation Studio had no `WhatsNextCard` and a broken deep link.**
   `selectedReelId` defaulted to `reels[0]?.id` unconditionally -- a Reel
   arriving via cross-Studio navigation (from Book Studio's own "Direct the
   Animation" action, or from `reelWorkflow.ts`'s new recommendation) was
   silently ignored. A producer who clicked "continue" from anywhere else
   could land on the wrong Reel with no indication anything had gone wrong.
   This is exactly the PRD's item #5 ("Context Preservation") and item #10's
   underlying concern, made concrete.
2. **The Animation department had no resolver at all.** The ladder stopped at
   Artwork Studio's own complete state ("Open Animation Studio") -- once
   there, nothing told a producer what to do next, or when they were done.
   A real dead end (PRD item #13).
3. **Book Studio's chapter cards used navigational, not intentional,
   language**, and silently omitted the Artwork action entirely for chapters
   without a governed `SceneArtwork` slot yet -- an unexplained absence
   rather than an honest "not yet possible, and here's why."

## What shipped

### 1. `reelWorkflow.ts` -- the Animation department's ladder

A new entity-scoped `WorkflowResolver` (`apps/studio/frontend/src/workflow/reelWorkflow.ts`),
registered the same way `bookWorkflowResolver`/`heroWorkflowResolver` are:

```
Reel has no AnimationDirection yet  -> "Direct the animation" (deep link, incomplete)
Reel has >=1 AnimationDirection     -> complete, still deep-links to Animation Studio
```

The ladder deliberately stops there. Export/release status is never written
back onto the Reel entity -- it is a CLI/compiler action result, the same
reason `bookExperience.resolveMilestones()` already omits a "compiled"
milestone ("no honest data source... omitted rather than guessed"). Adding an
"exported" rung would mean guessing at data the client-side Canon graph does
not have. The "complete" state still carries a deep link (mirroring
`artworkWorkflow.ts`'s own complete state) so a producer revisiting a
finished Reel gets back to the Direction/Export tabs in one click rather than
a dead read-only card.

### 2. Animation Studio: the context-preservation fix + `WhatsNextCard`

`AnimationStudio.tsx` now consumes `useStudio()`'s `selectedId`/`selectedEntity`
the same way `ArtworkGenerationPanel.tsx` (v1.9.2) already established: a
`selectedId`-keyed effect (fires once per incoming navigation, not on every
unrelated `selectedEntity` change) that, when the incoming entity really is a
Reel this Studio has, sets `selectedReelId` to it and clears the selection.
`reels[0]` remains the fallback for a cold, non-deep-linked visit -- nothing
about the existing manual-selection UX changed.

`WhatsNextCard` is now mounted directly under the Reel selector, backed by
`resolveReelWorkflow(selectedReelEntity, entities)`. Because the recommendation
always concerns the Reel already open in this same Studio, `onExecute` does not
navigate (there is nowhere to navigate to) -- it scrolls/focuses the real
control that performs the action: the "New Direction" name field when no
Direction exists yet, or the Direction list when one already does. This is the
Engine's "Executable" rule applied to a same-Studio recommendation rather than
a cross-Studio one.

### 3. Book Studio: intent language + honest disabled state

Chapter cards' Artwork action:

- Renamed from the navigational "Open in Artwork Studio" to the intent
  language the PRD's item #3 asks for -- `"🎨 Illustrate Chapter N"` when
  unillustrated, `"View Illustration -- Chapter N"` once it has a published
  take.
- When a chapter has **no** governed `SceneArtwork` slot at all (so there is
  genuinely nowhere for the button to deep-link -- confirmed by reading
  `ArtworkGenerationPanel.tsx`'s own Scene-mode resolution: `listSceneIllustrationTargets()`
  only ever returns Scenes that already resolve to a SceneArtwork record), the
  button now renders **disabled with a real reason** ("No Artwork slot exists
  yet for this chapter...") instead of vanishing. This is the honest version
  of "no dead ends" (PRD item #13): the action is explainable even when it
  cannot be performed, and nothing fabricates a click that would land nowhere.

### 4. Determinism test coverage

`scripts/workflow.determinism.test.ts` gained a "reel ladder" block: 7 new
assertions (no-direction state, deep-link target, incomplete flag, complete
state, milestone detail counting only this Reel's own Directions, complete-state
deep-link, order-independent determinism). `run-workflow-tests.sh`'s copy/rewrite
list was extended for the new module. All 61 assertions across every resolver
pass under the real resolver code (`node --experimental-strip-types`, no mocks).

## Declined, with reasons

The PRD's 19 items were evaluated against what already exists (the v4.28.0/
v4.29.0 Workflow Engine, the v1.13.0/v1.14.0 Navigator/ContextBanner/
BreadcrumbBar, the v2.6.1 Studio-level URL router) and what this release's
research established is genuinely not yet buildable honestly. Each decline
below is either "already shipped" or "would require recommending unperformable
work" -- never a silent scope cut.

- **"Record Narration" as a destination (item #1's example, item #6).**
  There is no Voice/Narration authoring Studio. Voice authoring for a
  Character (`VoiceLine`/`VoiceTake`) lives inside Hero Forge itself, and
  per-Scene narration (`Narration`/`generate_narration_take()`) is a CLI/
  production-job flow with no Studio surface at all -- confirmed by grepping
  the entire frontend for a Narration-authoring component and finding none.
  `heroWorkflow.ts` already documents exactly this dead-end rule for voice
  ("deep-linking to the Studio you're standing in is a dead click"); the same
  reasoning applies here with more force, since there is no Studio to link to
  at all. Recommending "Record Narration" would violate the Engine's own
  Honest rule ("never recommends unperformable work"). Building a real Voice
  authoring Studio for per-Scene narration is legitimate future work, but it
  is content-authoring infrastructure, not navigation -- squarely inside this
  PRD's own stated Out of Scope ("redesigning individual studios").
- **Extending the Book ladder into "create a Reel" for manuscript books.**
  Investigated directly: `storyReelProfile.ts` (Story Reel, v0.72.0) resolves
  Reels through `bookProfile.ts`'s page-composed (`Book.page_ids`) model.
  Every Reel in this Canon today was derived from a page-composed book
  (Detective Derivative); no Studio surface exists to create a Reel from a
  manuscript book (Vector and the other manuscript titles). Recommending
  "Create Story Reel" for a manuscript book's completed chapters would be
  exactly the unperformable-work case the Engine's Honest rule exists to
  prevent. `reelWorkflow.ts` is deliberately scoped to Reels that already
  exist; closing this gap for manuscript books is real, valuable, and
  explicitly out of this release -- a backend/pipeline change, not a
  navigation one.
- **A formal `NavigationIntentValidator` class (item #17).** The backend has
  a `CanonValidator` registry because it checks governed Canon *data*.
  Navigation intent is a frontend-only, data-free property: "does every
  resolver ladder terminate in a deep link or a documented local action,
  never null." `scripts/workflow.determinism.test.ts` already proves this
  for every registered resolver, against the real resolver code, on every
  commit -- a lighter, more honest mechanism than a runtime class with
  nothing in Canon to validate against.
- **A persistent Previous/Current/Next stepper bar on every screen (item
  #14).** The combination already mounted globally in `StudioShell.tsx` --
  `BreadcrumbBar` (item #15, already shipped v1.13.0), `ContinueCard`/
  `ProductionSidebar` (v1.14.0), and each Studio's own `WhatsNextCard` --
  already covers "where am I, what's next, what came before" without a
  fourth, redundant persistent UI element competing for the same space.
- **Full entity-level deep-link URL persistence beyond what v2.6.1 ships
  (part of item #10).** `router.ts`/`AppRouter.tsx` (v2.6.1) already
  round-trips the active *Studio section* through the URL on refresh/
  bookmark/share. Encoding the selected *entity* too is a real, separable
  enhancement, but the PRD's own Success Criteria section (the eight bullets
  it defines as "done") never mentions URLs, bookmarking, or browser history
  -- only primary actions, context transfer, and no-dead-ends, all addressed
  above. Scoping it in here would have doubled this release's blast radius
  for a capability its own acceptance bar does not ask for.
- **First-Time User Mode (item #16) and Demo Mode (item #18).** Both are
  onboarding/guided-tour features orthogonal to the routing and handoff work
  this release actually does, and each implies new UI chrome across every
  Studio (detection state, tour scripting, a skip/replay affordance). Neither
  is gated by this release succeeding or not; both are better scoped as their
  own release once the underlying routing they'd guide a user through
  (this one) has shipped.
- **Department Awareness / hiding "Studio" architecture (item #9).** Already
  substantially true: v4.26.0 ("Creative Campus") renamed every Studio to
  creative-department language a first-time user would recognize (Hero
  Forge, Story Forge, Artwork Studio's own "the art department" subtitle,
  Animation Studio's "the film studio"). No further renaming work was
  identified as missing.
- **A literal command-palette reading of item #1.** The PRD's own examples
  ("Write Chapter" -> Story Forge, "Illustrate Chapter" -> Artwork Studio)
  describe *task-oriented action labels replacing navigational ones* --
  exactly what shipped here for Book Studio's chapter cards, and what
  `WhatsNextCard`/`ContinueCard` already do everywhere else. A literal
  command-palette / global-search UI was not part of any of the PRD's
  concrete examples and would be new UI surface, not a resolver extension.

## Files changed

- `apps/studio/frontend/src/workflow/reelWorkflow.ts` (new)
- `apps/studio/frontend/src/workflow/index.ts`
- `apps/studio/frontend/src/studios/AnimationStudio/AnimationStudio.tsx`
- `apps/studio/frontend/src/studios/BookStudio/BookStudio.tsx`
- `apps/studio/frontend/scripts/workflow.determinism.test.ts`
- `apps/studio/frontend/scripts/run-workflow-tests.sh`
- `docs/architecture/INTENT_DRIVEN_NAVIGATION.md` (this file)

## Verification performed

- `npx tsc -b --force` across the frontend workspace: clean, zero errors.
- `scripts/run-workflow-tests.sh`: 61/61 assertions pass, including the 7 new
  reel-ladder assertions, against the real (not mocked) resolver code.
- Read-verified, not assumed: `ArtworkGenerationPanel.tsx`'s Scene-mode
  resolution to confirm the chapter card's disabled state names a real,
  accurate reason; `storyReelProfile.ts`/`bookProfile.ts` to confirm the
  Reel-creation gap for manuscript books before declining to paper over it;
  `AnimationStudio.tsx`'s pre-existing `selectedReelId` seeding to confirm
  the context-preservation bug was real, not hypothetical, before fixing it.
