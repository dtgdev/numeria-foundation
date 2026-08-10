# Creative Workflow Engine

*v4.29.0 -- the deterministic orchestration layer behind every
Studio's "What's next?" card. This is the permanent reference for
workflow orchestration; see also STUDIO_IDENTITY_GUIDE.md for the
card's visual contract.*

## What it is (and is not)

The engine answers one question -- **"What is the next meaningful
step?"** -- from governed Canon state alone. It is **not AI**: no
content generation, no story analysis, no subjective judgment. Four
rules govern every recommendation:

1. **Deterministic** -- identical Canon state always produces the
   identical recommendation (proven by regression tests, below).
2. **Explainable** -- every recommendation carries an objective
   structural reason ("2 of 8 chapters have no prose yet."), never an
   analytical one ("your ending could be stronger").
3. **Executable** -- one click performs the action, landing the
   creator in the right Studio with the right entity preselected.
4. **Honest** -- work that cannot actually be performed from a click
   is never recommended. It may still appear as a milestone (the
   narration and voice rules below).

## Architecture

```
Canon entities (StudioContext)
        |
   src/workflow/           <- pure, side-effect-free TS
     types.ts              <- contract + resolver registry
     bookWorkflow.ts       <- Book resolver (entity-scoped)
     heroWorkflow.ts       <- Character resolver (entity-scoped)
     artworkWorkflow.ts    <- Artwork Studio resolver (surface-scoped)
        |
   WorkflowRecommendation  <- actionId, title, reason, milestones,
        |                     deepLink?, complete?
   WhatsNextCard           <- the one shared card (components/workflow/)
        |
   hosting Studio          <- executes: deep link (selectEntity +
                              setActiveSection) or local action
                              (compile, read, focus-record)
```

### The contract (`types.ts`)

- `WorkflowRecommendation { actionId, title, reason, milestones,
  deepLink?, complete? }` -- milestones are real states with real
  counts, never percentages. `complete: true` marks the terminal
  "everything is ready" state, which still carries an executable
  action (read / write the next story) -- never a dead
  "No recommendation".
- `WorkflowResolver { id, supports(entity), resolve(entity, entities) }`
  plus `registerWorkflowResolver()` / `resolveWorkflow()` -- the
  shell needs no Studio-specific logic; a future Studio adds a file
  under `src/workflow/` and mounts the card.
- **Two resolver shapes** exist by design: entity-scoped (Book, Hero
  -- registered in the registry) and surface-scoped (Artwork Studio's
  `resolveArtworkStudioWorkflow(entities)` -- the art department's
  next step is a property of the whole Canon, not one record).

### Execution responsibilities

The engine only *describes*; the hosting Studio *executes*:
cross-studio recommendations carry `deepLink {section, entityId?}`
and the host runs the v1.9.2 pattern (`selectEntity` +
`setActiveSection`); local recommendations (book.compile, book.read,
artwork.publish-focus) are mapped by `actionId` to the host's own
handlers. This keeps governed actions behind their own Studios.

## Shipped ladders

- **Book** (v4.28.0 ladder, migrated verbatim -- the ladder still
  lives in `bookExperience.resolveNextStep()`): write -> illustrate
  (only when a governed SceneArtwork slot exists) -> compile
  (page-composed) -> read. Narration: milestone only (no Studio
  surface records page narration). **v7.14.0 fix**: a Book that
  exists in Canon (title, summary, cast authored) but has had zero
  Scenes written yet used to fall all the way through to the "read
  the book" branch and claim "the book is ready to read" -- a real,
  honest-sounding lie. `resolveNextStep()` now checks
  `chapters.length === 0` first and returns `book.write` ("Write the
  first chapter"), but only when the Book also has no real
  `page_ids` -- older page-composed Books, which never had
  Scene-based chapters in the first place, still fall through
  correctly to `book.compile`.
- **Hero**: **v7.14.0 -- "Resume Existing Work Before Creating New
  Work"** -- before running its own portrait/first-story/next-story
  ladder, `resolveHeroWorkflow()` now checks every Book the hero is
  credited on (via the Book's own `primary_characters` field, not
  Scene-derived, so an outline-only Book with zero Scenes is still
  found) through `resolveBookWorkflow()`. If any of those Books has
  real unfinished work, the *furthest-along incomplete* one wins
  (write < illustrate < learning < compile < publish, tie-broken by
  Book id) and its recommendation is returned verbatim, with the
  reason prefixed by which Book needs attention. Only when the hero
  has no incomplete Book at all does the ladder fall through to its
  original portrait -> first story -> next story rungs. This is what
  makes "Vector" (a bare Character lookup) resume "Journey Through
  Space, Chapter 4 illustration" instead of proposing a new story --
  existing work always wins over creating something new. Voice:
  milestone only -- voice authoring lives inside Hero Forge itself,
  and a next step deep-linking to the Studio you are standing in is
  a click that performs nothing.
- **Artwork Studio**: focus the lowest-id Artwork record without a
  published take (its detail panel holds the real generate/approve/
  publish controls) -> Animation Studio when all are published.

## Testing

`scripts/workflow.determinism.test.ts`, run by
`scripts/run-workflow-tests.sh`: the workflow modules are
deliberately pure, erasable TypeScript, so the tests execute the
REAL resolver code under `node --experimental-strip-types` -- 60
assertions (grown from the original 18 as Reel, Draft Inventory,
Location Atlas, Scene Context, Concept Codex, and Writing Target
resolvers joined the engine) covering every rung of every shipped
ladder, deep-link targets, milestone truth, terminal states, and
identical-state/order-independence determinism. Run them whenever a
resolver changes.

## Integrating a future Studio

1. Add `src/workflow/<studio>Workflow.ts`: a pure resolve function
   with a fixed priority ladder over real Canon fields (required
   work first, then optional, then review, then read; never a
   completed action; every reason a checkable structural fact).
2. Entity-scoped? Register via `registerWorkflowResolver`.
   Surface-scoped? Export the resolve function directly.
3. Mount `WhatsNextCard` in the Studio and map `actionId`s to local
   handlers / deep links. No engine or shell changes.
4. Extend `scripts/workflow.determinism.test.ts` with the new
   ladder's cases.

## Boundaries (out of scope, by design)

AI recommendations, subjective scoring, story/educational/pacing
analysis, automatic execution, and cross-studio shell panels remain
excluded -- the engine is the deterministic foundation those could
later build on without changing this contract.
