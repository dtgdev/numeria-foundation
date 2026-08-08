# AI Story Architect (v4.8.0)

A collaborative planning workspace that sits before the Scene Writer
in Story Forge's pipeline:

```
Idea -> AI Story Architect -> Book Blueprint -> Chapter Outline ->
Scene Breakdown -> Scene Writer -> Scene Co-Pilot -> Illustration ->
Voice -> Animation
```

Governing rule, carried over unchanged from every prior AI-assisted
authoring release in this Foundation (`AI_ASSISTED_AUTHORING.md`):
**AI may recommend. Humans approve.** No manuscript text and no Canon
entity is ever written to disk without an explicit "Approve Blueprint
& Create Story" click from the author. Every field the AI proposes is
editable before that click.

## What ships in this Core Release

1. **Story Architect Workspace** (`StoryArchitectWorkspace.tsx`) -- a
   full-panel takeover reached from a new "+ AI Story Architect"
   toolbar button in Story Studio, alongside the existing "+ Forge
   Story" quick-scene path (kept, unchanged, as a secondary escape
   hatch -- see "Declined, with reasons" below for why both stay).

2. **Story Vision grounding + AI Book Blueprint proposal** -- one
   Anthropic tool-call (`generate_blueprint()`,
   `story_architect_service.py`) that takes an author's one-line brief
   plus an optional pre-selected Hero, resolves it against real Canon
   (`graph_service`'s live Characters/Concepts, `GUARDED_BY` edges for
   hero-appropriate concepts), and returns a full blueprint: title,
   summary, learning goal, target age range, Hero, primary Concept,
   and a full scene list. Every returned `hero_id`/`primary_concept_id`
   is checked against the real Canon id set the AI was given --
   fabricated ids fail loudly (`RuntimeError`), never silently pass
   through. See "Declined, with reasons" for why Tasks 2 and 3 of the
   original spec (a separate "Vision" round trip before "Blueprint")
   were consolidated into this one call.

3. **Editable Book Blueprint** -- title, summary, learning goal,
   Hero, Concept, and target age range are all plain editable fields
   in the workspace before publish; nothing is locked to the AI's
   first draft.

4. **Intelligent Scene Extraction** -- add, remove, merge, split,
   rename, and reorder (up/down) scenes before writing, via
   `storyArchitectProfile.ts`'s pure `addScene`/`removeScene`/
   `mergeScenes`/`splitScene`/`renameScene`/`updateScene`/
   `reorderScenes` helpers, each returning a new scene array rather
   than mutating in place.

5. **Story Arc Visualization** -- a horizontal strip mapping each
   scene's real `narrative_beat` (this Foundation's existing 8-key
   vocabulary: origin/call/first_failure/mentor/discovery/victory/
   lesson/next_adventure -- unchanged from `storyProfile.ts`) to the
   PRD's 7-stage display labels (Beginning/Discovery/Challenge/
   Breakthrough/Understanding/Resolution) via `arcStageForBeat()`.
   Display-only; the stored field stays the one already used
   everywhere else in Story Forge (Story Timeline, Book Outline).

6. **Dual Narrative/Educational Purpose per scene** -- every Scene
   Card carries both a `narrative_purpose` and `educational_purpose`
   field, editable independently.

7. **Editable Scene Cards** -- title, narrative purpose, educational
   purpose, emotion, and summary, each a plain form field.

8. **Story Architect Co-Pilot** -- `computeCoPilotNotes()` gives
   structural (not sentence-level) feedback with reasoning: flags a
   missing "Challenge"/"Failure" beat, a Concept with zero scenes
   introducing it, or back-to-back scenes sharing the same narrative
   beat. Same "explain the reasoning, never silently auto-fix"
   posture as every other Co-Pilot in this Foundation
   (`CONTEXTUAL_STORY_COPILOT.md`, `STORY_COPILOT.md`).

9. **Story Blueprint Health checklist** -- `computeBlueprintHealth()`
   surfaces real readiness facts (title present, Hero grounded,
   Concept grounded, at least one scene per required arc beat,
   age range sane) as a plain met/unmet list -- not a fabricated
   score.

10. **Automatic Canon Integration** -- on approval,
    `story_architect_service.publish()` writes, in one atomic batch:
    one real Book entity, one LearningObjective, N Scene entities
    (with `book: {id, type}`, deduped participants/concepts,
    `narrative_beat`), and N real `PART_OF_BOOK` Relationship entities
    (`chapter`, `scene_number`, `opening_scene` relationship
    properties) -- so every Scene is correctly ordered in the Book
    Outline the moment the author approves, with no manual "create six
    empty scenes" step. This also *fixes* a real, pre-existing gap:
    the standalone Scene creator (`SceneCreatorService`, v0.30) never
    wrote the `PART_OF_BOOK` relationship, only the inline `book:`
    field -- Scenes created that way were invisible to
    `getBookScenes()`. The new batch publish path creates both,
    atomically, for every Scene the Blueprint contains.

11. **Cinematic Transition on approval** -- reuses the existing
    `LivingBookOpening` component (built in v3.9.2 for the Storybook
    Cover flow) unchanged: Book opens, pages turn, then
    `handleOpenChapter(scene_ids[0])` opens Scene One in the same
    Scene Writer every other entry point already uses.

12. **Downstream Studios consume the same approved blueprint** -- by
    construction, not new plumbing: Artwork, Voice, and Animation
    Studios already resolve their targets from real Scene/Book/
    Relationship data (Scene Planning Studio, Artwork Generation
    Panel, Animation Studio all read `getBookScenes()` /
    `PART_OF_BOOK` / Scene fields). Because the Blueprint publish path
    writes exactly those same real entities and relationships, every
    downstream Studio sees the approved Blueprint automatically. No
    Studio was touched to make this true.

## Batch validation (new, load-bearing detail)

`canon_validation.py`'s existing `validate_draft()` merges exactly one
phantom entity into a freshly-loaded Canon snapshot -- built for the
existing one-entity-at-a-time creator flows (Character, Relationship,
Concept, Scene). A Blueprint publish needs to validate a Book, a
LearningObjective, N Scenes, and N Relationships together, since they
reference each other and none of them exist on disk yet.
`story_architect_service._validate_batch()` generalizes this: it
merges *all* new phantom entities into one Canon snapshot at once,
then runs the same real `create_default_canon_validators()` set,
filtering diagnostics down to the batch's own proposed paths. This
reuses every existing validator unchanged -- it only widens how many
new entities can be checked together before anything is written.

## Declined, with reasons

- **A separate "Story Vision" AI round trip before "Book Blueprint."**
  The spec described these as two steps. In practice the grounding
  data (resolved Hero, resolved Concept, resolved age range) and the
  Blueprint proposal are one coherent output from one prompt -- a
  second round trip would only add latency for no additional
  correctness, since the same real Canon context is available to the
  AI either way. Consolidated into one `generate_blueprint()` call;
  documented directly in `StoryArchitectWorkspace.tsx`'s top comment.

- **Drag-and-drop scene reordering.** Implemented as up/down buttons
  instead. This Foundation has no drag-and-drop library anywhere in
  its dependency tree (`Artwork Take Gallery`, `Director Timeline`,
  and every other reorderable list in this codebase use button-based
  reordering too) -- adding one for a single new panel would be
  disproportionate new infrastructure for a Core Release. Buttons
  give the same outcome.

- **A literal "Chapter" entity type.** As documented since v4.5.0
  (`livingWorkspaceProfile.ts`), this Foundation has no distinct
  Chapter entity -- a Book's chapters *are* its ordered Scene sequence
  via `PART_OF_BOOK`. The Blueprint's "Scene Outline" already *is* the
  Chapter Outline the PRD describes; inventing a second, parallel
  Chapter entity would fork the data model this release explicitly
  builds on.

- **A "prose completed" status distinct from "Scene exists."** The
  PRD's Task 8 implies a Story Outline checklist that marks a scene
  done only once its manuscript prose is written. This Foundation has
  no persisted manuscript-body field and no reopen-and-edit capability
  for a Scene's prose (documented at length in `livingWorkspaceProfile.ts`
  since v4.5.0) -- `BookOutline`'s existing "written" status has
  always meant "a real Scene entity exists at this ordinal position,"
  not "prose is finished." Rather than fabricate a completeness signal
  Canon doesn't carry, this release keeps that existing, honest,
  binary definition. The practical effect: immediately after
  Blueprint approval, `BookOutline` will show all N scenes as
  checked -- which is literally true (the entities exist) even though
  the author hasn't opened the Scene Writer for most of them yet. This
  is an inherited, pre-existing constraint of the Foundation, not a
  new gap this release introduces.

- **A live "Estimated Reading Time" field.** The spec's "Book
  Blueprint" mockup implies one. This Foundation has no real reading-
  speed model or word-count-to-minutes governance data, so a number
  here would be fabricated precision. Declined in favor of a real,
  counted fact instead: "Story Length: N scenes."

- **Wiring Assessment Studio / a live Lesson Studio creator flow.**
  Neither exists in this Foundation -- Lessons are compiler-authored
  from Canon (`CompileLessonsStage`), and there is no Assessment
  Studio at all. Task 13's "downstream studios consume the blueprint"
  requirement is satisfied for every Studio that *does* exist
  (Artwork/Voice/Animation, see above); inventing new Studios to
  satisfy a requirement about Studios that don't exist is out of
  scope for this release.

## Files changed

New:
- `apps/studio/backend/app/models/story_architect.py`
- `apps/studio/backend/app/services/story_architect_service.py`
- `apps/studio/backend/app/routers/story_architect.py`
- `apps/studio/frontend/src/api/storyArchitect.ts`
- `apps/studio/frontend/src/studios/StoryStudio/storyArchitectProfile.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.css`

Modified:
- `apps/studio/backend/app/main.py` -- registers
  `story_architect_router`.
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.tsx` --
  `refreshStudio` destructure; `architectOpen`/`architectCinematic`
  state; `handleOpenStoryArchitect`/`handleBlueprintPublished`/
  `handleArchitectCinematicComplete`; "+ AI Story Architect" toolbar
  button; full-takeover early returns for the Workspace and the
  `LivingBookOpening` cinematic transition, wired to the existing
  `handleOpenChapter()`.

## Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean,
  zero errors, across the full frontend workspace including
  `StoryArchitectWorkspace.tsx` and the `StoryStudio.tsx` wiring.
- `ast.parse()` on all 4 new/modified backend files -- clean. No
  network access or working Python venv is available in this sandbox
  (the checked-in `.venv` symlink targets a path that only exists on
  the developer's real machine, and the sandbox's system Python is a
  different, ABI-incompatible minor version than the venv's compiled
  `pydantic-core` extension) -- `ast.parse` plus manual review against
  already-proven sibling modules (`scene_creator_service.py`,
  `ai_assist_service.py`, `canon_validation.py`) is the verification
  bar this constraint allows, consistent with every backend-touching
  release in this session.
- Confirmed no hook-ordering violation: all `useState` calls in
  `StoryStudio.tsx` execute before the new conditional early returns
  (`architectCinematic`/`architectOpen`), and no hook is called after
  them.
- Confirmed `BookOutline` (mounted at `StoryStudio.tsx` line ~1129)
  already renders from `getBookScenes()` / `buildChapterOutline()`,
  so the Blueprint publish flow's new `PART_OF_BOOK` relationships
  make every approved Scene appear there automatically -- satisfies
  Task 8 through existing infrastructure plus the relationship-
  creation fix in `_plan_batch()`, with no new component needed.
- Real-schema cross-check: confirmed `Book` required fields
  (`id, title, type, status, version`), `LearningObjective` required
  fields (`id, name, type, status, version, objective, grade_band`),
  the `NUM-BOOK`/`NUM-LO` id prefixes, and the governed
  `grade-bands.yaml` vocabulary ("Early"/"Explorer"/.../"Master")
  against real files in `knowledge/books/`, `knowledge/learning-
  objectives/`, and `knowledge/curriculum/grade-bands.yaml` before
  writing `_plan_batch()`/`resolveGradeBandName()`.


## v4.8.1 -- Per-Scene Characters + Location

A closer re-read of the PRD's Task 7 Scene Card mockup (`Characters: Vector,
Gradient` / `Location: Compass Forest`) found a real, non-fabrication gap in
the v4.8.0 Core Release: every scene's `participants` list was hardcoded to
just `[hero_id]`, and there was no field at all for a Scene's `location` --
even though both are real, already-governed Canon fields (`Scene.participants`
is a flat Character-id list; `Scene.location` is a real `{id}` reference to a
`Location` entity, confirmed against `knowledge/scenes/*/entity.yaml` and
`knowledge/locations/*/entity.yaml`). This patch closes that gap.

### What changed

- **AI drafting.** `generate_blueprint()`'s tool schema now lets the AI
  optionally propose up to 3 secondary Characters (beyond the Hero) and one
  Location per scene, grounded in the real Character/Location lists already
  assembled for context (`_build_context()`). Exactly the same "real ID or
  nothing" discipline as `hero_id`/`primary_concept_id`: any character or
  location ID the model returns that isn't in the known-ID set is silently
  dropped (not surfaced as fact), since these are optional supplementary
  fields rather than the required grounding fields.
- **Editable Scene Cards.** Each Scene Card now has a "Characters" multi-select
  (every real Character except the Hero, who is always included and shown as
  a fixed note) and a "Location" single-select ("No location set" plus every
  real Location), both fully editable regardless of what the AI proposed.
- **Publishing.** `buildPublishScenes()` now sends `participants: [hero_id,
  ...scene.characters]` (deduplicated) instead of always just `[hero_id]`,
  and a `location_id` per scene. `_plan_batch()` writes `location: {id:
  ...}` onto the Scene entity exactly matching the real Scene schema's shape
  (no `type` key, matching every existing real Scene) when a Location was
  set. `validate()` checks every scene's `location_id` against real Canon
  the same way it already checked `participants`/`concepts`.
- **Merge/Split/Add scene editing** (Task 4) extended: `mergeScenes()` unions
  both scenes' Characters and keeps whichever scene had a Location set;
  `addScene()`'s blank scene starts with no secondary Characters and no
  Location, same as it always started with no title/summary.

### Files changed

Modified:
- `apps/studio/backend/app/models/story_architect.py` -- `characters`,
  `location_id`, `location_name` on `StoryArchitectSceneDraft`; `location_id`
  on `StoryBlueprintSceneInput`.
- `apps/studio/backend/app/services/story_architect_service.py` -- system
  prompt rule 9; `_build_context()` Characters/Locations sections and
  `character_id`/`location_id` known-ID sets; `_tool_schema()` scene item
  `character_ids`/`location_id` properties; `generate_blueprint()` per-scene
  filtering against known IDs; `_plan_batch()` writes `location` onto the
  Scene entity; `validate()` checks `location_id` existence.
- `apps/studio/frontend/src/api/storyArchitect.ts` -- `characters`,
  `location_id`, `location_name` on `StoryArchitectSceneDraft`; `location_id`
  on `StoryBlueprintSceneInput`.
- `apps/studio/frontend/src/studios/StoryStudio/storyArchitectProfile.ts` --
  `listLocationOptions()`; `addScene()`/`mergeScenes()` carry the new fields;
  `buildPublishScenes()` sends real per-scene participants and location.
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`
  -- per-scene Characters multi-select and Location select in the Scene Card.

### Verification

- `npx tsc -b --force` (all `*.tsbuildinfo` cleared first) -- clean, zero
  errors, including `noUnusedLocals`/`noUnusedParameters` strict checks
  against the new `locationOptions` variable and select handlers.
- `ast.parse()` on both modified backend files -- clean.
- Confirmed the real Scene `location` field shape (`{id: NUM-LOC-...}`, no
  `type` key) against 10 real Scene entities in `knowledge/scenes/`, and the
  real `Location` prefix (`NUM-LOC`) and required fields
  (`id, name, type, status, version`) in
  `packages/numeria-forge/src/numeria_forge/domain/canon/prefixes.py`.


## v4.10.0 -- Visual Story Blueprint

### Vision

The PRD (labeled "v4.8.1" by its author, but shipped as v4.10.0 -- see
"Versioning note" below) diagnosed the Scene Outline as "powerful, but it
still feels like filling out a long form": every Scene exposed every
editable field simultaneously, and the Story Arc / Story Blueprint Health
cards were text-heavy. The stated goal was a presentation redesign only --
"the interface should disappear, the story should become the focus" -- with
an explicit instruction not to touch the underlying Story Architect
workflow, Blueprint generation, Scene validation, Story Health computation,
Canon grounding, Learning Identity, AI generation, or Publishing.

### Design -- scoped to a Core Release

The PRD's 13 sections were implemented in full, with three deliberate
scope decisions:

- **Section 6 (AI Illustration Placeholder).** The "Generate Concept Art"
  button renders but is inert (`cursor: not-allowed`, an explanatory
  `title`, no `onClick`). At Blueprint stage no Scene entity exists yet in
  Canon -- there is no real ID for any backend artwork-generation call to
  target. Wiring the button to a fabricated or no-op action would violate
  this codebase's "honest computed, never fabricated" convention; a real
  "Generate Concept Art" integration is future work for once Scenes become
  real entities (post-publish, in Artwork Studio, which already exists).
- **Section 10 (Scene Relationships).** Implemented as a single honest
  line -- "Continues from Scene N" naming the immediately preceding scene's
  real title -- rather than a dependency graph. The PRD itself says "no
  graph visualization required, simple is better," and Scenes at Blueprint
  stage have no authored dependency data beyond their sequence order, so a
  richer graph would have to invent relationships that don't exist yet.
- **Section 12 (Story Preview).** The PRD's mockup describes the player as
  moving "automatically... Scene by Scene." Implemented instead as
  author-driven Prev/Next stepping with no auto-advance timer: a fixed
  per-scene dwell time is an invented pacing number with no source of
  truth (scene text length varies by 10x across the Blueprint), and a
  fabricated timer would contradict the same "honest computed" convention.
  The rest of section 12 (title/purpose/emotion/illustration
  placeholder/summary per scene, no editing controls visible) is
  implemented as specified.

Everything else in the PRD -- Scene Cards with Overview/Edit modes and
single-open-at-a-time Progressive Disclosure, the horizontal Story Flow
Rail, calm CSS-transition motion (with a `prefers-reduced-motion` fallback
on every new file), hero avatar portraits via the existing `GeometricAvatar`
+ `getEntityAccent()`, the compact toolbar with a "More" overflow menu,
the collapsed Live Story Progress bar, and the Introduce/Practice/
Challenge/Master Educational Journey strip -- shipped as specified.

### Implementation

**New pure helpers** in `storyArchitectProfile.ts` (all reuse existing data,
no new authored/stored fields):

- `duplicateScene()` -- clones a scene verbatim (`"{title} (Copy)"`) and
  inserts it after the original, for the toolbar's "Duplicate" action.
  Distinct from `splitScene()`, which halves one scene into two renamed
  parts.
- `computeBlueprintProgress()` -- a `{ percent, metCount, totalCount }`
  view over the exact same `BlueprintHealthCheck[]` that
  `computeBlueprintHealth()` (v4.8.0, unchanged) already produces. No new
  completeness logic, just a percentage instead of a checklist.
- `EDUCATIONAL_JOURNEY_STAGES` / `educationalJourneyStageForBeat()` -- a
  display-only 4-stage (Introduce/Practice/Challenge/Master) remap of the
  same real, governed `narrative_beat` vocabulary, using the same
  technique as the pre-existing `arcStageForBeat()`.

**Five new components**, all under
`StoryArchitect/components/`, each with its own `.css` (motion tokens from
`tokens.css`, a closing `prefers-reduced-motion` block):

- `SceneCard` -- Overview mode (title, beat badge, one-line purpose,
  emotion, hero-avatar cast row, location, "Continues from Scene N", the
  inert illustration placeholder) and Edit mode (the full v4.8.0 form,
  unchanged). A toolbar (↑ ↓ Duplicate Delete + a "More ⋯" menu holding
  Merge/Split) replaces the old always-visible action row. Exactly one
  `SceneCard` is expanded at a time, driven by `expandedIndex: number |
  null` in the parent workspace.
- `StoryFlowRail` -- a horizontal, clickable rail of beat nodes (using the
  existing `arcStageForBeat()`), replacing the old static "Story Arc"
  list. Clicking a node sets `expandedIndex` and smooth-scrolls to that
  Scene Card via its `id="story-architect-scene-{index}"`.
- `EducationalJourney` -- the 4-stage strip; highlights the actively-edited
  Scene's mapped stage only while `expandedIndex !== null`, so it never
  implies a fabricated "current progress" state when nothing is selected.
- `BlueprintProgress` -- collapsed-by-default bar + percentage; clicking
  expands the same `BlueprintHealthCheck[]` list the old always-visible
  checklist rendered.
- `StoryPreview` -- a modal storyboard overlay with Prev/Next/Close and no
  editing controls, per the scoping note above.

**Workspace rewrite.** `StoryArchitectWorkspace.tsx`'s blueprint-stage JSX
was rewritten to wire these together: `expandedIndex`/`previewOpen` state,
an `entitiesById: Map<string, CanonEntity>` (`useMemo`) so `SceneCard` can
resolve real per-character accent colors, `blueprintProgress` and
`activeStageKey` derived via `useMemo`, and a `handleSelectFlowNode()`
that expands + scrolls. The Story Arc and Scene Outline Cards were
replaced by `StoryFlowRail`/`EducationalJourney`/`SceneCard` instances;
the Story Blueprint Health Card was replaced by `BlueprintProgress`. A
"+ Add Scene" button (calling the existing `addScene()`) remains below the
Scene Card list since the PRD's compact per-card toolbar has no room for
it. `handleGenerate()`, `handleApprove()`, the "vision" stage, and the
Story Architect Co-Pilot Card are untouched, per Task 13.
`StoryArchitectWorkspace.css` had its now-dead rules
(`.story-architect-arc*`, `.story-architect-scene-card*`,
`.story-architect-scene-actions`, `.story-architect-scene-fields`,
`.story-architect-health-list`) removed and a Focus Mode dimming rule
added (`.story-architect-scene-list.has-active-scene .scene-card:not(
.scene-card-active) { opacity: 0.55; }`).

### Versioning note

The PRD's author labeled this release "v4.8.1," but that tag already
exists in this repository's history (an earlier, unrelated release: "per-
scene Characters + Location fields," documented above). This release
shipped as **v4.10.0** instead -- the next version after v4.9.0 ("Living
Story Companion"), which had just been completed and tagged before this
PRD arrived.

### Files changed

New:
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/SceneCard/{SceneCard.tsx,SceneCard.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryFlowRail/{StoryFlowRail.tsx,StoryFlowRail.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/BlueprintProgress/{BlueprintProgress.tsx,BlueprintProgress.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/EducationalJourney/{EducationalJourney.tsx,EducationalJourney.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryPreview/{StoryPreview.tsx,StoryPreview.css}`

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/storyArchitectProfile.ts`
  -- `duplicateScene()`, `computeBlueprintProgress()`/`BlueprintProgress`
  interface, `EDUCATIONAL_JOURNEY_STAGES`/`educationalJourneyStageForBeat()`.
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`
  -- blueprint-stage layout rewritten around the five new components.
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.css`
  -- dead rules removed, Focus Mode dimming rule added.

### Declined, with reasons

- **"Generate Concept Art" wired to real generation** -- declined; no
  Scene entity ID exists at Blueprint stage. The button is present but
  inert with an explanatory tooltip, consistent with "honest computed,
  never fabricated." Real artwork generation already exists in Artwork
  Studio once Scenes are published.
- **Scene Relationships as a dependency graph** -- declined in favor of a
  single "Continues from Scene N" line. The PRD explicitly asks for "no
  graph visualization," and no richer dependency data is authored at this
  stage to visualize honestly.
- **Story Preview auto-advancing on a timer** -- declined in favor of
  manual Prev/Next. A fixed per-scene dwell time has no real data source
  (scene lengths vary widely) and would be an invented pacing number.
- **Characters field redesigned as chip-toggle UI** -- declined. The
  existing `ChipPicker` component is single-select only; building a new
  multi-select chip component was out of scope for a release whose PRD
  explicitly asks to preserve existing functionality. The native
  `<select multiple>` from v4.8.1 is unchanged, just relocated into
  `SceneCard`'s Edit mode.

### Verification

- `npx tsc -b --force` (frontend) -- clean, zero errors, including the
  import-path depth arithmetic across all five new nested component
  directories and `noUnusedLocals`/`noUnusedParameters` strict checks.
- Confirmed no references remain to the removed CSS classes
  (`story-architect-arc*`, `story-architect-scene-card*`,
  `story-architect-scene-actions`, `story-architect-scene-fields`,
  `story-architect-health-list`) anywhere under `apps/studio/frontend/src/`.
- Confirmed no new CSS references a nonexistent design token (grepped for
  `--numeria-shadow-md` and `--numeria-brand`, neither of which exists in
  `tokens.css`; all new files use the real `--numeria-shadow-small` and
  `--numeria-canon-blue`).
- `handleGenerate()`, `handleApprove()`, `validateStoryBlueprint()`,
  `publishStoryBlueprint()`, and the "vision" stage are byte-identical to
  before this release -- confirmed by diff review, satisfying the
  acceptance criterion that "existing backend APIs and Canon model remain
  unchanged."


## v4.10.1 -- Living Storyboard

### Vision

Building directly on v4.10.0's redesign, this PRD asked for the Blueprint
to feel like "walking through Pixar's story room": scenes as a horizontal
filmstrip with artwork placeholders, a single large scene "canvas" for the
one being worked on, hero portraits with speaking-role indicators,
emotional and educational progression ribbons across the whole story,
lightweight scene-to-scene continuity badges, small contextual AI Director
suggestions, an auto-playing storyboard, and per-scene status badges --
all without adding editing controls.

### Design -- scoped to a Core Release

All ten features shipped, with data-honesty scoping on three of them:

- **Hero Presence speaking-role indicators (Lead/Supporting/Cameo).**
  Computed, not authored: the Hero is always Lead (the Story Architect
  always includes them in every scene); every other Character is
  "Supporting" if they appear in at least half the Blueprint's scenes,
  "Cameo" otherwise. This 50% threshold is a documented design choice
  (`computeSpeakingRoles()`), not an invented dramaturgical judgment --
  there's no dialogue at Blueprint stage to analyze for actual prominence.
- **Scene Status (Draft/Reviewed/Approved/Published badges).** The PRD's
  mockup asks for a 4-state workflow badge, but no such workflow exists
  as real per-scene data at Blueprint stage -- the whole Blueprint
  publishes atomically via the single "Approve Blueprint & Create Story"
  action, so every scene is identically un-published until that one
  action fires. Implementing four distinct states would fabricate review/
  approval history that was never recorded. Scoped instead to an honest
  2-state **Draft/Ready** badge computed from real field completeness
  (`computeSceneCompleteness()`): "Ready" once title, both purposes,
  emotion, and summary are all filled in.
- **Play Storyboard autoplay.** v4.10.0 deliberately kept Story Preview
  manual-only because a fixed per-scene dwell time would be an invented
  pacing number. This PRD explicitly asks for autoplay, so rather than
  decline it again, `computeSceneDisplayDurationMs()` derives each
  scene's dwell time from that scene's own real word count at a 140-wpm
  silent-reading pace, clamped to 4-15 seconds. This resolves the earlier
  concern honestly instead of overriding it: the timing is still real
  data, just autoplay is now the default rather than opt-in. Any manual
  Prev/Next/Play-Pause action hands control back to the viewer, and
  autoplay stops (doesn't loop) at the last scene.

Everything else -- the Filmstrip's thumbnails, the large single-scene
canvas, the Story Arc Ribbon's real per-scene emotion display, the
Learning Progress Ribbon's per-scene ticks, "Continues from"/"Leads to"
badges, and the capped-at-3 Director's Notes -- shipped exactly as
specified.

### Implementation

**New pure helpers** in `storyArchitectProfile.ts`:

- `computeSpeakingRoles(scenes, heroId) -> Map<id, SpeakingRole>` --
  Lead/Supporting/Cameo from real participation frequency (see above).
- `computeSceneCompleteness(scene) -> "draft" | "ready"` -- the honest
  2-state Scene Status substitute (see above).
- `computeDirectorSuggestions(scene) -> DirectorSuggestion[]` (max 3) --
  the same rule-based heuristic-engine discipline `computeCoPilotNotes()`
  already established, narrowed to one scene: missing emotion, missing
  educational purpose, a very short narrative purpose, no summary, no
  location, no supporting cast. Returns the first three unmet checks.
- `computeSceneDisplayDurationMs(scene) -> number` -- autoplay timing
  from real word count (see above).

**Two new components**, both under `StoryArchitect/components/`:

- `StoryboardFilmstrip` -- supersedes `StoryFlowRail` (v4.10.0, now
  retired and deleted). A horizontal scroll of thumbnail cards, each
  showing the same inert illustration placeholder every Scene Card
  shows, the real title, emotion, a truncated one-line purpose, and a
  Draft/Ready status dot. A trailing "+ Add Scene" tile replaces the
  standalone button that used to sit below the old vertical list.
- `StoryArcRibbon` -- the emotional-progression ribbon. Deliberately
  displays each scene's real, author-typed `emotion` text in sequence
  rather than inventing a sentiment score or valence color scheme --
  freeform emotion text has no governed vocabulary to map onto a
  "positive/negative" scale honestly.

**Enhanced existing components:**

- `EducationalJourney` -- now takes `scenes`/`activeIndex`/`onSelect`
  instead of a single `activeStageKey`, rendering a small numbered tick
  per scene under its real, governed stage (same
  `educationalJourneyStageForBeat()` remap as before), so the "across
  scenes" distribution the PRD asks for is visible, not just the one
  scene currently open.
- `SceneCard` -- doubles as the large single-scene "canvas" now (only
  the active scene ever renders it -- no more vertical list, so the old
  Focus Mode dimming CSS was removed as dead code). Gained a speaking-
  role `Badge` per cast member, a "Leads to Scene N" line alongside the
  existing "Continues from," a Draft/Ready status `Badge` in the
  toolbar, and a Director's Notes box (shown only in Overview mode, so
  it never sits on top of the edit form).
- `StoryPreview` -- gained autoplay (default on) with a Play/Pause
  control; per-scene timing from `computeSceneDisplayDurationMs()`.

**Workspace rewrite.** `StoryArchitectWorkspace.tsx`'s "Story Flow" +
"Scene Outline" Cards were merged into one "Storyboard" Card:
`StoryboardFilmstrip` -> `StoryArcRibbon` -> `EducationalJourney` -> the
single `SceneCard` canvas. State changed from v4.10.0's single
`expandedIndex` (which conflated "which scene is visible" with "is it
being edited") to `activeIndex`/`canvasEditing`: a derived `displayIndex`
clamps automatically to a valid scene (defaulting to Scene 1, falling
back gracefully if the active scene is deleted/merged away) with no
`useEffect` needed to keep it in sync. `speakingRoleById` is computed
once via `useMemo`; `directorSuggestions` recomputes only for the active
scene. `handleGenerate()`, `handleApprove()`, the "vision" stage, and the
Story Architect Co-Pilot Card are untouched.

### Files changed

New:
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryboardFilmstrip/{StoryboardFilmstrip.tsx,StoryboardFilmstrip.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryArcRibbon/{StoryArcRibbon.tsx,StoryArcRibbon.css}`

Deleted (superseded):
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryFlowRail/{StoryFlowRail.tsx,StoryFlowRail.css}`

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/storyArchitectProfile.ts`
  -- `computeSpeakingRoles()`, `computeSceneCompleteness()`,
  `computeDirectorSuggestions()`, `computeSceneDisplayDurationMs()`.
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/EducationalJourney/{EducationalJourney.tsx,EducationalJourney.css}`
  -- per-scene ticks.
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/SceneCard/{SceneCard.tsx,SceneCard.css}`
  -- canvas mode, role badges, "Leads to," status badge, Director's Notes.
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryPreview/{StoryPreview.tsx,StoryPreview.css}`
  -- autoplay.
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`
  -- Filmstrip + Canvas layout; `activeIndex`/`canvasEditing` state.
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.css`
  -- Focus Mode dimming rule removed (dead code), canvas whitespace rule
  added.

### Declined, with reasons

- **Literal Draft/Reviewed/Approved/Published per-scene workflow** --
  declined; no such workflow persists at Blueprint stage (publishing is
  atomic across the whole Blueprint). Implemented as an honest 2-state
  Draft/Ready completeness badge instead of fabricating review history.
- **Sentiment-colored Story Arc Ribbon** -- declined; freeform `emotion`
  text has no governed vocabulary to map onto a positive/negative scale.
  The ribbon shows each scene's real emotion text in sequence instead.
- **Speaking-role inference from dialogue prominence** -- declined; no
  dialogue exists at Blueprint stage. Roles are computed from real
  scene-participation frequency instead.

### Verification

- `npx tsc -b --force` (frontend, `*.tsbuildinfo` cleared first) --
  clean, zero errors, across the two new nested component directories
  and the deleted `StoryFlowRail` directory.
- Confirmed no remaining code references to `StoryFlowRail`,
  `expandedIndex`, or the retired `.story-architect-scene-list`/
  `.has-active-scene` classes anywhere under `apps/studio/frontend/src/`
  (only explanatory doc-comment mentions of the retired names remain).
- Confirmed no new CSS references a nonexistent design token (grepped
  `--numeria-shadow-md`/`--numeria-brand` against every file this
  release touched -- none found).
- `handleGenerate()`, `handleApprove()`, `validateStoryBlueprint()`,
  `publishStoryBlueprint()`, and the "vision" stage are unchanged from
  v4.10.0, satisfying the acceptance criterion that Story Architect
  generation/validation/publishing/Canon grounding remain unchanged.

## v4.11.0 -- Architect as Primary Workspace

### Vision

The user's own framing, verbatim: "The AI Story Architect should become
the primary creative workspace. I shouldn't have to leave it to write
the story... Vision -> AI Blueprint -> Storyboard -> Write Scene 1 ->
Refine -> Approve -> Write Scene 2 -> Review Book -> Publish. Not:
Architect -> Generate -> Leave Architect -> Open Another Screen -> Find
Scene -> Write." Before this release, real manuscript prose could only
be written in a separate screen (`LivingStoryCanvas`, reached by
publishing a Blueprint first, then finding the right Scene in a second
creator flow). This release adds a real per-scene lifecycle --
**Blueprint -> Write -> Review -> Approved** -- directly onto the same
Scene Card canvas the Storyboard already renders, so planning, writing,
reviewing, and locking in a scene never require leaving this workspace.

### Research finding that shaped the design

Before writing any code, this release traced where a Book's actual
reader-facing prose comes from. `numeria_forge.books.composer.compose_book()`
reads `narration_text=(narration.get("text") or "").strip()` from a
separate, real `Narration` Canon entity (`NUM-NARR` prefix, its own
`approval_status`/`reading_level` fields, resolved via `resolve_book()`
in `numeria_forge/books/resolver.py`) -- **not** from `Scene.summary`.
Narration has existed since v0.70.0 ("Book Composition Pipeline") as a
deliberately separate, hand-authored entity with its own lifecycle, and
today it is authored directly as Canon YAML, with no Studio UI at all.

This meant `Scene.summary` was never the manuscript in the first place
-- in the Story Architect's own publish pipeline it's a short synopsis
capped at 2000 characters (`StoryBlueprintSceneInput.summary`,
`app/models/story_architect.py`), while `LivingStoryCanvas`'s *separate*
Scene-creator pipeline (`api/scenes.ts`) already treats a same-named
`summary` field as up to 20,000 characters of real manuscript text.
Rather than overload one field with two conflicting meanings and a
mismatched length cap, this release adds a **new** `draft` field,
distinct from `summary`, as the Write stage's manuscript target.

### Design decisions

- **New `draft: string` field on `StoryArchitectSceneDraft`** (frontend
  `api/storyArchitect.ts`, backend `StoryArchitectSceneDraft`) and on
  the publish-time `StoryBlueprintSceneInput` (`draft: str = Field(default="",
  max_length=20000)`, matching `LivingStoryCanvas`'s own manuscript-length
  precedent, not the 2000-char `summary` synopsis cap). Always `""` on a
  freshly AI-generated scene -- the AI tool schema (`_tool_schema()`)
  deliberately has no field for it, preserving this module's own
  founding rule: "AI is a collaborative architect, never the author."
  `summary` is untouched and keeps its role as the short structural
  synopsis Blueprint stage, Story Preview, and the Filmstrip already
  read.
- **`SceneLifecycleStage` = `"blueprint" | "write" | "review" | "approved"`**,
  stored as `sceneStageOverrides: Record<number, SceneLifecycleStage>`
  in `StoryArchitectWorkspace.tsx` -- index-keyed, the same convention
  `activeIndex`/`expandedIndex` already established in v4.10.0/v4.10.1
  (and the same accepted reorder-drift caveat those already carry).
  Every scene's *starting* stage is computed, never fabricated:
  `computeInitialSceneStage()` returns `"write"` if `draft` already has
  content, `"blueprint"` otherwise -- so re-opening a Blueprint never
  silently resets progress. Every stage change after that is an
  explicit author action (clicking a stepper pill or a stage-footer
  button); nothing regresses or advances a scene's stage on its own.
  `"approved"` in particular is *never* computed -- it only happens
  when the author explicitly clicks "Approve Scene."
- **`StageStepper`** (inside `SceneCard.tsx`) replaces the old Draft/
  Ready `Badge` in the toolbar -- four clickable pills, current stage
  highlighted, always reachable in either direction (an author who
  wants to jump straight to Review, or back to Blueprint, always can;
  nothing is hard-gated except the primary "Start Writing" CTA, which
  stays disabled until `computeSceneCompleteness()` says the Blueprint
  fields are actually filled in).
- **Real estate reclaimed for writing** (the PRD's own phrase, from the
  user's original question: "manage the real estate"): Write/Review/
  Approved stages render a new `.scene-card-manuscript` view instead of
  the Blueprint Overview -- the illustration placeholder and Director's
  Notes box (both Blueprint-stage-only concerns) are replaced by a
  large manuscript `TextArea` (Write/Review) or the approved read-only
  text (Approved). Structural Blueprint fields stay reachable at every
  stage via the same title-click-to-edit toggle this component already
  had -- nothing about Blueprint editing was removed, only decluttered
  from the Write/Review/Approved views.
- **`computeSceneReviewNotes()`** (new, `storyArchitectProfile.ts`)
  reuses `copilotProfile.ts`'s existing Story Coach heuristics
  (`computeStoryCoachNotes()`, `computeReadingGradeLevel()`,
  `gradeLevelLabel()`) against the scene's own `draft` text, rather
  than building a second heuristic engine for the Review stage. Only
  the note text is reused, mapped onto the existing `DirectorSuggestion`
  shape -- the richer `MarginSuggestion` type (with its `wordSwap`/
  `rangeReplace` apply-suggestion machinery) is intentionally not
  pulled in, since a Scene Card has no click-to-apply target the way
  `LivingStoryCanvas`'s manuscript editor does.
- **`computeStoryboardStageSummary()`** (new) gives the Storyboard
  header a one-line "2 Approved · 1 Review · 3 Write · 2 Blueprint"
  rollup so the whole story's writing progress reads in a glance,
  matching v4.10.1's own "5-10 second" bar for the rest of the
  Storyboard.
- **Filmstrip thumbnail status dot** now reflects real stage (Blueprint/
  Write/Review/Approved -> muted/blue/amber/green) instead of the old
  Draft/Ready 2-state dot, which the stage strictly extends.
- **Publish stays a soft, non-blocking signal.** "Approve Blueprint &
  Create Story" is completely unchanged -- `handleApprove()`,
  `validateStoryBlueprint()`, and `publishStoryBlueprint()` were not
  touched. If any scene isn't yet marked Approved, a plain informational
  line appears near the publish button ("Not every scene is marked
  Approved yet -- that's just a personal writing checkpoint, not a
  Canon requirement") -- never a hard block, matching this session's
  consistent "soft signal over hard gate" convention for anything that
  isn't a real Canon constraint.
- **`draft` publishes as a plain extra field on the real Scene entity**
  (`_plan_batch()` in `story_architect_service.py`: `if scene.draft:
  scene_data["draft"] = scene.draft`, mirroring how `emotional_beat`/
  `location` are already conditionally added). Canon's `EntitySchemaValidator`
  only checks for required fields being present (`REQUIRED_FIELDS_BY_TYPE`);
  it has no "extra fields forbidden" rule, so this is safe without any
  Canon schema change, exactly as `characters`/`location_id` were added
  in v4.8.1.

### Implementation

New/changed pure helpers in `storyArchitectProfile.ts`:
`SceneLifecycleStage`, `SCENE_LIFECYCLE_STAGES`, `computeInitialSceneStage()`,
`computeSceneReviewNotes()`, `StoryboardStageSummary`,
`computeStoryboardStageSummary()`. `addScene()`/`mergeScenes()`/
`buildPublishScenes()` updated to carry the new `draft` field (`splitScene()`/
`duplicateScene()` already spread `...scene`, so no change was needed there).

`SceneCard.tsx` gained: `StageStepper` (inline sub-component), a
`stage`/`onChangeStage` prop pair, a `.scene-card-manuscript` view for
Write/Review/Approved (manuscript `TextArea`, word count, stage-footer
buttons), and a `computeSceneReviewNotes()`-backed Review Notes list.
The Blueprint Overview `<button>` became a `<div role="button"
tabIndex={0}>` so a real nested "Start Writing" `<button>` can sit
beside it without invalid HTML nesting.

`StoryArchitectWorkspace.tsx` gained `sceneStageOverrides` state,
`getSceneStage()`/`setSceneStage()` accessors, `stageByIndex`/
`activeStage`/`stageSummary` derived values (all `useMemo`), and wires
them into `SceneCard`, `StoryboardFilmstrip`, the new stage-summary
line, and the new soft approval note.

Backend: `app/models/story_architect.py` gained `draft` on both
`StoryArchitectSceneDraft` and `StoryBlueprintSceneInput`.
`app/services/story_architect_service.py`'s `_plan_batch()` gained the
conditional `scene_data["draft"]` write.

### Files changed

New: none (all changes extend existing files).

Modified:
- `apps/studio/backend/app/models/story_architect.py`
- `apps/studio/backend/app/services/story_architect_service.py`
- `apps/studio/frontend/src/api/storyArchitect.ts`
- `apps/studio/frontend/src/studios/StoryStudio/storyArchitectProfile.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/SceneCard/{SceneCard.tsx,SceneCard.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryboardFilmstrip/{StoryboardFilmstrip.tsx,StoryboardFilmstrip.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.css`

### Declined, with reasons

- **Wiring `Scene.draft` into the Book compiler's rendered prose
  (`Narration.text`)** -- declined for this release. The compiler's
  reader-facing text is, and remains, a separately-authored `Narration`
  entity with its own approval workflow (v0.70.0). Auto-flowing
  `draft` into `Narration.text` would require the Write stage to also
  own Narration's `approval_status`/`reading_level` fields and decide
  how post-approval draft edits reconcile with an already-approved
  Narration -- a materially different design problem from "let the
  author write without leaving the Architect," and a reasonable next
  release rather than part of this one.
- **A dedicated Narration authoring UI inside the Story Architect** --
  declined for the same reason; today Narration has no Studio UI
  anywhere in the codebase, and building one is out of scope for a
  release about removing context-switching in the Architect specifically.
- **Hard-gating "Approve Blueprint & Create Story" on all scenes being
  Approved** -- declined; per-scene Approved is a real, explicit author
  action, but it is a writing-progress signal the author invented by
  clicking a button, not a Canon-level constraint, so blocking publish
  on it would contradict this session's "never fabricate a hard gate
  from a soft signal" convention. A plain informational note near
  Publish was used instead.
- **A `reviewed` intermediate stage between Review and Approved** --
  declined; the PRD's stated flow was "Write Scene 1 -> Refine ->
  Approve," which maps cleanly onto Write -> Review -> Approved. A
  fifth stage would add complexity without a corresponding real signal
  to compute or record.

### Verification

- `npx tsc -b --force` (frontend) -- clean, zero errors.
- `python3 -c "import ast; ast.parse(...)"` against both modified
  backend files -- clean.
- Confirmed `EntitySchemaValidator`/`REQUIRED_FIELDS_BY_TYPE` has no
  "extra fields forbidden" rule before relying on that to publish
  `draft` without a Canon schema change.
- Confirmed `_tool_schema()` (the AI generation tool schema) has no
  `draft` property, so the AI cannot author manuscript prose -- only a
  human can, preserving this module's founding "AI never writes the
  scene" rule.
- Confirmed `handleApprove()`, `validateStoryBlueprint()`, and
  `publishStoryBlueprint()` are byte-for-byte unchanged from v4.10.1.

## v4.11.2 -- Living Writing Experience

### Vision

The user's PRD (verbatim core philosophy): "When you're writing, the
manuscript is the stage. Everything else becomes the supporting cast."
Their stated problem: almost half the Write-stage screen was occupied
by chrome useful only occasionally (filmstrip, ribbons, illustration
placeholder, progress bars), leaving too little room for the one thing
an author spends 90% of their time doing -- writing. The PRD listed 10
feature areas (Focus Writing Mode, a Floating AI Companion with a
10-action radial menu, a Living Hero Companion, Cinematic Writing
Icons, Adaptive Layout per stage, a Cinematic Sidebar, Live
Inspiration, Beautiful Motion, Reading Mode, and a "Space First"
philosophy) plus explicit Acceptance Criteria (writing canvas >= 75% of
the screen in Write mode; only one primary action visible at any
moment; AI tools consolidated into a single floating companion; sidebar
collapses to compact icons; Blueprint/Writing/Review have distinct
layouts; Reading Mode hides all editing controls; motion stays subtle
and accessible; existing Architect/Co-Pilot/Canon workflows unchanged;
`tsc -b --force` clean).

### Research findings

- **Real AI-assist infrastructure to reuse**: `api/ai.ts` already
  exposes a generic `generateAiDraft({entity_type, brief, partial})` and
  `getAiStatus()` (distinguishes "not configured" from "unreachable").
  The established convention from `refineCoPilot.ts` (v4.2.0) is to
  build an explicit "keep every plot event and character action exactly
  as written, change only how it's expressed" instruction for rewrites,
  and always read the AI's text back from `result.draft.summary`
  regardless of the field it's ultimately applied to. This meant the
  PRD's AI actions could be built as real calls rather than invented
  capability.
- **No literal Character Consistency data available**: the PRD's
  "Character Consistency" AI action would need the hero's canonical
  signature artifact (`heroArtifact`), which Story Architect doesn't
  fetch today (`checkCharacterGuardian()` in `copilotProfile.ts` needs
  it and nothing upstream provides it here). Declined rather than
  faked.
- **Existing global sidebar already serves the "Cinematic Sidebar"
  ask**: `ContextPanel`/Navigator (v1.13.0/v1.14.0/v1.14.1) is already
  a collapsible, icon-based sidebar mounted globally in `StudioShell`.
  A second, Story-Architect-specific collapsing sidebar would be
  redundant chrome, not less of it.
- **The workspace is a normal in-page panel, not a fixed-viewport
  modal**: `.story-architect-workspace` is a centered, scrollable
  860px column mounted in place of the Story Forge canvas -- there is
  no full-screen takeover precedent to reuse safely without risking
  trapping Close/Back-to-Vision/Approve off-screen.

### Design decisions

- **Focus Writing Mode as a `layoutMode` axis, orthogonal to per-scene
  `stage`**: `layoutMode: "storyboard" | "focus"` is computed from the
  active scene's stage (`blueprint` -> `storyboard`; `write`/`review`/
  `approved` -> `focus`), with a `manualLayoutOverride` escape hatch in
  both directions ("Back to Storyboard" while writing; "Focus writing"
  while still reviewing the board) that never changes the scene's real
  lifecycle stage -- purely a view choice, reset whenever the author
  picks a different scene or explicitly changes stage. This keeps
  "distinct layouts per stage" honest without inventing a fourth stage
  or a separate state machine that could drift from the real one.
- **The >=75% canvas criterion is met by widening the workspace and
  the manuscript textarea, not a fixed-position full-screen overlay**:
  `.story-architect-workspace-focus` widens the column from 860px to
  1100px, and `.scene-card-canvas-focus .scene-card-manuscript-textarea`
  sets `min-height: 68vh`. This is a normal, scrollable in-page panel
  the whole time -- Close/Back-to-Vision/Approve remain reachable by
  scrolling rather than trapped behind a modal takeover, which felt
  safer than reimplementing the workspace as a portal.
- **Floating Co-Pilot instead of a literal radial menu**: the PRD
  specified a "radial menu of 10 actions." A radial menu is a
  significant new interaction pattern with real accessibility risk
  (no natural tab order, awkward touch targets) for a payoff that a
  simple popover list already delivers just as honestly. Built
  `WriteCoPilotMenu` as a sticky bottom-right trigger + vertical action
  list instead, matching the existing `.scene-card-more-menu` /
  `FieldCoPilot` popover conventions already used throughout Story
  Architect and the Living Story Canvas.
- **5 real AI actions, not 10 invented ones**: audited every PRD menu
  item against `generateAiDraft()` before including it. Shipped:
  Continue Writing, Make More Cinematic, Add Emotion, Simplify for Age,
  Ground in the Symbol -- each grounded only in fields the author
  actually set (hero name, concept, this scene's own emotion, target
  age). "Check Learning" reuses the existing `computeSceneReviewNotes()`
  heuristic (a Review-stage feature since v4.11.0) via a plain
  "switch to Review" action rather than a second AI call for the same
  signal. "Add Humor" / "Increase Suspense" / "Rewrite Dialogue" /
  "Character Consistency" were declined (see below).
- **Every AI action returns a preview, never a silent apply**:
  `WriteCoPilotMenu` always shows the AI's result in a preview card
  with explicit "Use This" / "Discard" buttons -- consistent with
  every other Co-Pilot in this codebase (Title/Opening/Dialogue/Refine),
  never auto-writing over the author's manuscript.
- **Toolbar declutters once a scene leaves Blueprint**: Move Up/Down/
  Duplicate/Delete move into the existing "More" menu for Write/Review/
  Approved stages, leaving only the Stage Stepper, a "Read" trigger,
  and "More" visible -- the closest honest reading of "only one primary
  action visible at any moment" without removing real functionality
  the author still needs occasionally.
- **Reading Mode as a single-scene overlay, not a whole-book reader**:
  `SceneReadingMode` shows one scene's real `scene.draft` prose,
  paragraph-split, with no editing controls at all -- reusing
  `StoryPreview.css`'s fixed-overlay/fade-in conventions but scoped to
  the scene the author is actually working on. If `draft` is empty, it
  says so honestly rather than falling back to the short `summary`
  synopsis (a different field with a different purpose, per v4.11.0).
- **Living Hero Companion is a real-data badge, not an invented
  personality**: `WriteHeroCompanion` shows the hero's real name plus
  the active scene's real `emotion` field next to the existing
  `GeometricAvatar`, with a subtle CSS breathing animation (disabled
  under `prefers-reduced-motion`). No new dialogue, mood detection, or
  companion "personality" was added -- see Declined below.

### Implementation

New pure helpers: `writeCoPilot.ts` (`WriteCoPilotAction` type/labels/
icons, `actionAppliesAsAppend()`, `buildWriteCoPilotBrief()`).

New components:
- `WriteCoPilotMenu` -- floating trigger + popover action list + AI
  preview/apply flow, wired into `SceneCard`'s Write-stage manuscript
  view (context grounded in `resolvedHeroName`/`primaryConceptName`/
  `scene.emotion`/`targetAgeLabel`/`scene.draft`; `onApply` writes back
  through the existing `onUpdate({ draft })` path; `onCheckLearning`
  calls `onChangeStage("review")`).
- `SceneReadingMode` -- distraction-free single-scene overlay, opened
  from a new "Read" toolbar button on Write/Review/Approved stages.
- `WriteHeroCompanion` -- compact hero+emotion badge, rendered in the
  new Focus layout header.

`SceneCard.tsx` gained: `totalScenes`/`primaryConceptName`/
`targetAgeLabel`/`focusMode` props, a `readingOpen` local state wired
to `SceneReadingMode`, toolbar decluttering (Move/Duplicate/Delete fold
into "More" once `stage !== "blueprint"`), and `WriteCoPilotMenu`
wired into the Write-stage textarea's footer row.

`StoryArchitectWorkspace.tsx` gained `manualLayoutOverride` state, a
derived `layoutMode`, and a derived `targetAgeLabel`. The Blueprint/
Publishing render branch now splits on `layoutMode`: `"storyboard"`
renders exactly what v4.10.1/v4.11.0 already rendered (Grounded
In/Book Blueprint/Storyboard/Progress/Co-Pilot Notes cards, unchanged);
`"focus"` renders a new minimal header (`WriteHeroCompanion` + "Back to
Storyboard" + scene position) plus a widened `SceneCard`
(`focusMode` prop). A small "Focus writing ->" button appears inside
the Storyboard canvas whenever the active scene's stage isn't
Blueprint but the author has manually pinned the Storyboard view.

### Files changed

New:
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/writeCoPilot.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/WriteCoPilotMenu/{WriteCoPilotMenu.tsx,WriteCoPilotMenu.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/SceneReadingMode/{SceneReadingMode.tsx,SceneReadingMode.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/WriteHeroCompanion/{WriteHeroCompanion.tsx,WriteHeroCompanion.css}`

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/SceneCard/{SceneCard.tsx,SceneCard.css}`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.css`

### Declined, with reasons

- **Literal 10-action radial menu** -- declined in favor of a popover
  action list (`WriteCoPilotMenu`); same "one consolidated entry point"
  outcome the PRD wanted, without inventing a new, less accessible
  interaction pattern for a codebase that has none today.
- **"Add Humor" / "Increase Suspense" / "Rewrite Dialogue" AI actions**
  -- declined for this release; nothing in the PRD or existing Co-Pilot
  family defines what "more suspenseful" or "funnier" means in a way
  distinct from the shipped actions (cinematic/emotion/simplify/
  grounded already cover tone and register), and adding lookalike
  buttons with near-duplicate briefs would dilute the menu rather than
  add real capability. "Rewrite Dialogue" already exists as its own
  dedicated `DialogueCoPilotPanel` (v4.1.0) elsewhere in the writing
  surface; duplicating it here would fragment where dialogue editing
  lives.
- **"Character Consistency" AI action** -- declined; requires the
  hero's canonical signature artifact (`heroArtifact`), which Story
  Architect doesn't fetch today. Fetching it is a reasonable follow-up,
  not part of this release's honest-capability set.
- **A new Story-Architect-specific "Cinematic Sidebar"** -- declined;
  the existing global `ContextPanel`/Navigator (v1.13.0-v1.14.1) already
  provides a collapsible, icon-based sidebar mounted in `StudioShell`.
  A second one would be redundant chrome, the opposite of "Space
  First."
- **Idle-cursor "Live Inspiration" prompts** -- declined; nothing in
  the codebase can honestly detect creative "stuckness" versus a normal
  thinking pause, and a timer-based nudge would be an invented signal,
  not a real one, contradicting this session's "honest computed, never
  fabricated" convention.
- **Fixed-position full-screen Focus takeover (portal/modal)** --
  declined in favor of widening the existing in-page panel. A true
  full-screen takeover would need its own escape/close handling
  separate from the workspace's existing Close/Back-to-Vision/Approve
  controls, adding real complexity for a visual difference the widened
  panel + tall textarea already achieves.
- **A literal "Living Hero Companion" personality (dialogue, mood
  detection, idle animations beyond a breathing pulse)** -- declined;
  the PRD's own inspiration list (Notion AI, Final Draft) doesn't
  actually feature talking mascots, and inventing hero "thoughts" would
  violate the "AI never writes the scene" / no-fabricated-capability
  conventions this module has held since v4.8.0.

### Verification

- `npx tsc -b --force` (frontend) -- clean, zero errors (after fixing
  one relative-import path bug in `WriteHeroCompanion.tsx` caught by
  the same build).
- Confirmed `handleApprove()`, `validateStoryBlueprint()`,
  `publishStoryBlueprint()`, and the Vision stage are byte-for-byte
  unchanged from v4.11.0.
- Confirmed every `WriteCoPilotMenu` action is a real `generateAiDraft()`
  call with no client-side fallback text, and that its preview/apply
  flow never writes to `scene.draft` without an explicit "Use This"
  click.
- Confirmed `SceneReadingMode` renders `scene.draft` only (never
  `scene.summary`) and contains zero editable controls.
- Manually traced the `layoutMode` derivation and `manualLayoutOverride`
  reset points (`handleSelectScene`, both `onChangeStage` call sites)
  to confirm a scene never gets stuck in the wrong layout after a
  reorder/duplicate/merge/split.

## v4.11.3 -- Book Summary Co-Pilot

### Vision

User feedback on v4.11.2's build: the Book Blueprint's `Summary` field
(the whole-book synopsis shown alongside "Grounded In: Hero/Concept/
Audience") had no AI assist at all -- no dictation, no AI refine --
even though every comparable text field elsewhere in the Story
Architect/Living Story Canvas family (Title, Opening, Dialogue,
Scene manuscript) already has one or both. Ask: add dictation and an
AI refiner to the Summary field, grounded in the same real fields the
"Grounded In" card already shows.

### Research findings

- `refineCoPilot.ts` (v4.2.0, lives under `LivingStoryCanvas/`) already
  defines a real, reusable `RefineFocus` taxonomy (clarity/vivid/
  tighten/age-appropriate/grounded) with honest `focusLabel()`/
  `focusInstruction()` functions -- pure, no React, trivially
  reusable from Story Architect. `storyArchitectProfile.ts` already
  imports across this same module boundary (from `LivingStoryCanvas/
  copilotProfile.ts`), so doing the same here follows precedent.
- `refineCoPilot.ts`'s own `RefineContext`, however, expects deep Hero
  DNA fields (`mathematicalSymbol`, `signatureArtifact`,
  `signatureQuote`) that Story Architect doesn't fetch -- it only has
  what the Blueprint's "Grounded In" card already shows (hero name,
  concept name, learning goal, target age). Reusing `RefineContext`
  as-is would mean fabricating those fields.
- `RefineCoPilotPanel.tsx` and `VoiceCoPilotPanel.tsx` are both wired
  tightly to `LivingStoryCanvas`'s `MarginSuggestion`/undo-stack
  machinery and (for voice) a full cinematic recording overlay with
  waveform, voice commands, and session history -- built for a
  many-paragraph manuscript, not a one-paragraph book synopsis.
  Reusing them wholesale would drag in an apply path Story Architect
  doesn't have (it just calls `setSummary()` directly) and UI
  complexity disproportionate to a single short field.
- `FieldCoPilot.tsx` (the trigger + anchored-panel shell) is generic
  and had no Story-Architect consumer yet -- a clean reuse point for
  the Refine trigger's chrome (open/close, keyboard, focus
  management, "Grounded in: ..." header) without any of the
  margin-suggestion machinery.
- `speech-recognition-shim.d.ts` (v4.4.0) already declares the
  `SpeechRecognitionLike` ambient type Voice Storytelling uses --
  reusable as-is for a second, simpler dictation control.

### Design decisions

- **Reuse `RefineFocus`/`focusLabel()`/`focusInstruction()` verbatim,
  new context type**: `bookSummaryCoPilot.ts` imports the real focus
  taxonomy from `refineCoPilot.ts` rather than redefining "Improve
  Clarity" a second time, but defines its own `BookSummaryContext`
  (heroName/conceptName/learningGoal/targetAgeLabel/summaryText) and
  `buildBookSummaryRefineBrief()` grounded only in fields Story
  Architect actually has.
- **`FieldCoPilot` shell, bespoke panel content**: `BookSummaryCoPilot`
  wraps `FieldCoPilot` for the Refine trigger (free "Grounded in: ..."
  header, close button, keyboard handling) but writes its own simple
  panel body -- focus chips, a real `generateAiDraft()` call, and a
  preview with Use This / Edit First / Discard -- rather than
  `RefineCoPilotPanel`'s `MarginSuggestion` apply path, since Story
  Architect's `onUpdate`-style `setSummary()` needs no suggestion
  queue or undo slot of its own.
- **Dictation as a plain start/stop button, not a cinematic overlay**:
  reuses the real `SpeechRecognitionLike` browser API (same shim
  Voice Storytelling declared) but skips the waveform, voice
  commands, storytelling-mode cleanup, and session history -- those
  exist to support dictating an entire multi-paragraph scene over
  several minutes; a one-paragraph synopsis just needs "record, show
  the transcript, let me choose Replace/Append/Discard."
- **Every result previewed, never silently applied**: both Refine and
  Dictate show their output and require an explicit click (Use This /
  Replace Summary / Append) before `onApply()` ever touches
  `summary` state -- consistent with every other Co-Pilot in this
  codebase.

### Implementation

New pure helpers: `bookSummaryCoPilot.ts` -- re-exports `RefineFocus`/
`REFINE_FOCUSES`/`focusLabel`/`focusInstruction` from
`LivingStoryCanvas/refineCoPilot.ts`; adds `BookSummaryContext`,
`buildBookSummaryRefineBrief()`, `buildBookSummaryGroundingLabel()`.

New component: `BookSummaryCoPilot` -- a small toolbar rendered
directly beneath the Summary `TextArea` in the "Book Blueprint" Card.
Left side: a `FieldCoPilot`-shelled "✨ Refine" trigger. Right side: a
"🎙 Dictate" button using the existing `SpeechRecognitionLike` shim,
with a transcript preview offering Replace Summary / Append / Discard.

`StoryArchitectWorkspace.tsx`: wired `<BookSummaryCoPilot>` into the
Summary `FormField`, passing `resolvedHeroName`/`primaryConceptName`/
`learningGoal`/the existing `targetAgeLabel`/`summary`, with `onApply`
wired straight to `setSummary()`.

### Files changed

New:
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/bookSummaryCoPilot.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/BookSummaryCoPilot/{BookSummaryCoPilot.tsx,BookSummaryCoPilot.css}`

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`

### Declined, with reasons

- **Reusing `RefineCoPilotPanel`/`VoiceCoPilotPanel` directly** --
  declined; both are built around `LivingStoryCanvas`'s
  `MarginSuggestion`/undo-stack apply path and (for voice) a
  many-minute cinematic recording experience, neither of which fits
  a single short synopsis field with a plain `setSummary()` apply
  path. Reused their pure logic (`RefineFocus` taxonomy, the
  `SpeechRecognitionLike` shim) instead of their heavier components.
- **A full cinematic dictation overlay for this field** -- declined;
  proportionate scope for a one-paragraph synopsis is a plain
  start/stop control with a transcript preview, not a waveform/
  voice-commands/session-history experience built for a manuscript.
- **Fabricating `mathematicalSymbol`/`signatureArtifact` grounding for
  the Refine brief** -- declined; Story Architect doesn't fetch Hero
  DNA today, so the "Ground in the Symbol" focus is grounded honestly
  in the concept name only, not an invented symbol string.

### Verification

- `npx tsc -b --force` (frontend) -- clean, zero errors (after fixing
  a wrong relative-import depth in `bookSummaryCoPilot.ts` caught by
  the same build).
- Confirmed both Refine and Dictate require an explicit user action
  (Use This / Replace Summary / Append) before `summary` state
  changes -- no silent AI or transcript writes.
- Confirmed `BookSummaryCoPilot` only renders inside the Blueprint
  stage's "Book Blueprint" Card (unaffected by v4.11.2's Focus
  layout, which hides that Card entirely during Write/Review/
  Approved).

## v4.12.0 -- Living Story Workspace

### Vision

The user's PRD argued the Story Architect is "trying to be three
products simultaneously" (AI Story Architect / Storyboard-Production
Board / Manuscript Editor), citing a screenshot with Grounded In, Book
Blueprint, Learning Goal, Storyboard, Filmstrip, Scene Card, Director's
Notes, Illustration placeholder, and Blueprint status all visible at
once. It proposed a full Progressive Disclosure redesign (5 stages, a
floating "AI Companion," a redesigned Scene Card, quiet inspiration
notes, a "Cinematic Writing Canvas," a meaning-coded color language,
and a "Living Progress" emoji journey replacing percentages), but
explicitly flagged one change as **"my biggest recommendation"**: once
a Blueprint exists, "Grounded In" (and, by the same logic, "Book
Blueprint"/"Learning Goal") should collapse into a compact "Story DNA"
summary ribbon, expandable on request, to "reclaim a significant
portion of the screen for the storyboard and manuscript without losing
any capability."

An attached `frontend.pdf` was fetched and text-extracted; it turned
out to be screenshots of the already-shipped current app (the v4.11.3
"✨ Refine / 🎙 Dictate" buttons and the v4.11.0 stage stepper), not a
new visual mockup -- confirming the text PRD is the authoritative spec
for this release.

### Research findings

- `BlueprintProgress.tsx` (shipped in v4.10.0) is already a compact,
  collapsible single bar -- it is not one of the panels the user is
  pointing at. The real space cost is the "Grounded In" Card and the
  "Book Blueprint" Card (including its Learning Goal field), both of
  which render in full every time the Blueprint stage/layout is
  active.
- Story Architect has no book-level "narrative direction" concept --
  the PRD's own ribbon example (`🎯 Direction`) doesn't correspond to
  any real field this app fetches or computes.
- Story Architect has no data for post-Blueprint production milestones
  (Directed/Illustrated/Narrated/Published) -- those live in separate
  dedicated Studios (Artwork Studio, Animation Studio, Production
  Studio), not in this component.

### Design decisions (Core Release scope)

Per this session's scoping convention, v4.12.0 ships only the
explicitly-flagged "biggest recommendation" plus a light, token-only
visual polish -- not the full 5-stage redesign:

1. **Story DNA Ribbon** -- a new `StoryDnaRibbon` component. Once the
   storyboard layout is active (a Blueprint always exists by then),
   "Grounded In" + "Book Blueprint" collapse by default into a single
   pill-shaped row: `🧭 Hero → Concept`, `👦 Ages X–Y (grade band)`,
   `📖 Title`, plus an "Edit Blueprint" button. Clicking the ribbon (or
   the button) expands back to the original, fully editable Cards,
   which gain a "Collapse" action to return. No field or capability is
   removed -- only deferred until asked for.
2. **Cinematic Writing Canvas (light polish)** -- the Focus-mode
   manuscript textarea (`.scene-card-canvas-focus
   .scene-card-manuscript-textarea`) now uses the real
   `--numeria-font-family-serif` token, slightly larger/looser line
   height, and the existing `--numeria-shadow-small`/
   `--numeria-shadow-focus` tokens for a page-like feel. No new colors
   or background tokens were invented.

### Implementation

- `StoryDnaRibbon.tsx`/`.css` (new) -- grounded only in real fields
  (heroName/conceptName/gradeBandName/targetAgeMin/targetAgeMax/
  title). Outer element is `<div role="button" tabIndex={0}>` (not a
  native `<button>`) so the real `Button` "Edit Blueprint" can legally
  nest inside it, mirroring `SceneCard`'s v4.10.0 precedent for the
  same HTML-nesting constraint.
- `StoryArchitectWorkspace.tsx` -- added `blueprintDetailsExpanded`
  state (default `false`). The storyboard-layout branch now renders
  `StoryDnaRibbon` when collapsed, or the original "Grounded In" +
  "Book Blueprint" Cards (each's existing `action` slot now carries a
  "Collapse" button) when expanded.
- `SceneCard.css` -- added the cinematic-canvas textarea rules scoped
  to `.scene-card-canvas-focus` only, so the Blueprint-stage layout is
  unaffected.

### Files changed

New:
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryDnaRibbon/{StoryDnaRibbon.tsx,StoryDnaRibbon.css}`

Modified:
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/SceneCard/SceneCard.css`

### Declined, with reasons

- **Floating single "AI Companion" replacing all AI entry points** --
  declined; `WriteCoPilotMenu` and `BookSummaryCoPilot` are each
  scoped to a specific field/stage with grounded context particular to
  that field. Merging them into one floating global control would
  either lose that grounding specificity or require rebuilding both
  from scratch for one release; kept as two focused entry points.
- **Meaning-coded color language system** (blue/green/gold/purple/
  red/cyan) -- declined; a systematic recolor of every status/tone
  across the Story Architect is a larger, higher-risk visual pass than
  this release's scope, and no such tokens exist today to build it on
  honestly.
- **"Living Progress" emoji journey** (🌱→📖→🎬→🎨→🎙→✨) replacing the
  percentage/stage indicator -- declined; Story Architect has no real
  computed data for Directed/Illustrated/Narrated/Published -- those
  stages live in separate dedicated Studios (Artwork Studio, Animation
  Studio, Production Studio). Fabricating those stages here would
  violate the "honest computed, never fabricated" convention.
- **Rebuilt Production stage inside Story Architect** -- declined;
  duplicative of the existing dedicated Production Studio.
- **`🎯 Direction` field in the Story DNA ribbon** -- declined; kept
  the ribbon to Hero/Concept/Age/Title only, since Story Architect has
  no book-level narrative-direction concept to draw an honest value
  from.
- **Full 5-stage Progressive Disclosure field visibility spec** --
  declined for this release; the ribbon collapse addresses the
  specific "biggest recommendation" the user called out, without
  re-architecting per-field visibility across all 5 stages in one
  pass.

### Verification

- `npx tsc -b --force` (frontend) -- clean, zero errors.
- Confirmed the Story DNA Ribbon's outer `<div role="button">` +
  nested `Button` avoids invalid `<button>`-in-`<button>` nesting
  (caught before running tsc, same pattern as `SceneCard`'s v4.10.0
  Blueprint overview).
- Confirmed the cinematic-canvas CSS is scoped only to
  `.scene-card-canvas-focus`, leaving the Blueprint-stage layout and
  non-focus manuscript view unchanged.
- Confirmed no field or capability was removed -- expanding the ribbon
  restores the identical, fully editable Grounded In + Book Blueprint
  Cards.

## v4.12.1 -- FieldCoPilot Off-Screen Panel Fix

### Bug

Reported via screenshot: opening the Book Summary "✨ Refine" panel
rendered it partially hidden behind the Studio's left navigation
rail, with the leftmost ~150px of the panel's text clipped/unreadable
("d in:" instead of "Grounded in:", etc.).

### Root cause

`FieldCoPilot`'s panel is `position: absolute; right: 0`, so it
always grows *leftward* from its trigger button. That's fine for
triggers positioned well inside the content column, but the Book
Summary "Refine" button sits close to the left edge of the Book
Blueprint Card, right next to the Studio's nav rail. Growing a
360px-wide panel leftward from that position pushed most of it off
the left edge of the viewport, underneath the (opaque, higher
stacking) nav rail.

### Fix

`FieldCoPilot` now measures its own panel via `useLayoutEffect` right
after it opens. If the panel's `getBoundingClientRect().left` would
be less than 8px (i.e. it's about to spill off-screen), it flips to
a `field-copilot-panel-grow-right` class (`left: 0` instead of
`right: 0`), growing the panel rightward from the trigger instead.
This is a shared component used by every Co-Pilot panel (Title,
Opening, Dialogue, Refine, Book Summary), so the fix benefits all of
them automatically -- no per-caller changes needed.

### Files changed

- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.tsx`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.css`

### Verification

- `npx tsc -b --force` -- clean.
- Confirmed the flip only fires when the panel would actually clip
  (left < 8px), so triggers with plenty of room keep the existing
  grow-left behavior unchanged.

## v4.12.2 -- Honest "Silent Preview" Note on Play Storyboard

### Report

User watched "Play Storyboard" (the Story Preview autoplay overlay)
and reported "no sound" -- a reasonable expectation, since narrated
playback exists elsewhere in the app (StoryReel's `PlayMode.tsx`,
v0.73.0/v1.21.0).

### Why there's no audio to play

Story Preview plays back `StoryArchitectSceneDraft[]` -- plain
in-memory Blueprint objects (see `api/storyArchitect.ts`), not
published Canon `Scene` entities. The real narration chain
(`Scene`/`BookPage` -> `Narration` -> `VoiceLine` -> published
`VoiceTake`, resolved in `storyReelProfile.ts`) only exists once a
Book has been published and pages composed. Draft scenes being
storyboarded in the Story Architect haven't been published yet, so
there is no VoiceTake to honestly attach -- wiring up an `<audio>`
element here would either silently do nothing (the exact confusion
already reported) or require fabricating audio that doesn't exist for
a draft. Per this project's "honest computed, never fabricated"
convention, neither is acceptable.

### Fix

`StoryPreview`'s header now says outright: "🔇 Silent read-through --
narration comes after publishing", with a tooltip explaining why.
Silence is now a stated, understood property of the preview instead
of an unexplained gap.

### Declined

- **Wiring real narration audio into Story Preview** -- declined for
  this fix; it would require either publishing the Blueprint first
  (a bigger workflow change) or generating narration for unpublished
  drafts (a new, unscoped pipeline). Flagged as a natural follow-up
  once/if "preview narration for draft scenes" becomes its own
  request.

### Files changed

- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryPreview/StoryPreview.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/StoryPreview/StoryPreview.css`

### Verification

- `npx tsc -b --force` -- clean.

## v4.12.3 -- Auto-Growing Book Summary Field

### Report

Screenshot showed the Book Blueprint Summary textarea clipping its
own text mid-sentence ("...rescued by a mysterious bird with an
arrow-shaped head, but the ordeal leaves Vector confused and his--")
inside its fixed 2-row box, with no visual cue more text existed
below the fold besides a small manual resize handle.

### Fix

Added an opt-in `autoGrow` prop to the shared `TextArea` component
(`components/ui/TextArea/TextArea.tsx`) -- off by default, so every
other caller (Learning Goal, Co-Pilot preview panels, Dictation
preview, etc.) keeps its existing fixed-height behavior unchanged.
When `autoGrow` is set, a `useLayoutEffect` resets the textarea's
height to its `scrollHeight` on every value change (and on mount, so
a field that already holds a long value opens at full height instead
of starting truncated) -- no flash, since it runs before paint. The
manual resize handle and internal scrollbar are turned off in this
mode (`resize: none; overflow-y: hidden`), since a JS-driven height
makes both the wrong affordance.

Wired onto the Book Blueprint's Summary field only, per the reported
issue -- the field now grows to fit whatever the author writes.

### Files changed

- `apps/studio/frontend/src/components/ui/TextArea/TextArea.tsx`
- `apps/studio/frontend/src/components/ui/TextArea/TextArea.css`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`

### Verification

- `npx tsc -b --force` -- clean.
- Confirmed `autoGrow` is opt-in only -- no other `TextArea` caller
  in the app passes it, so this change has zero effect anywhere else.

## v4.12.4 -- Fix v4.12.1's Off-Screen Check Against the Wrong Boundary

### Report

Follow-up screenshot showed the same Refine panel still cut off on
the left ("d in:" instead of "Grounded in:") even after v4.12.1's
fix, still hiding half the panel's content.

### Root cause

v4.12.1's flip check compared the panel's position against the
*browser viewport's* left edge (`rect.left < 8`). But the panel isn't
clipped by the viewport -- it's clipped by `.genesis-canvas`, the
Studio's main content pane (`StudioShell.css`), which has
`overflow: auto` and sits to the right of the navigation rail. A
panel growing left from a trigger near that pane's own left edge
overhangs *the pane*, not the window, and gets clipped there --
comfortably inside the actual viewport (`rect.left` was ~330px, well
past the `< 8` viewport check, but still past the content pane's own
left edge around x=380).

### Fix

Replaced the raw viewport check with `findClipBoundaryLeft()`, which
walks up from the panel to the nearest ancestor whose computed
`overflow-x` is `hidden`/`clip`/`auto`/`scroll` (i.e. the real
clipping boundary) and measures against *that* element's edge instead
of the window's. Falls back to the viewport edge (0) if no clipping
ancestor is found, preserving the original behavior for panels not
inside a scrollable pane.

### Files changed

- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.tsx`

### Verification

- `npx tsc -b --force` -- clean.
- Confirmed `.genesis-canvas` (`StudioShell.css`) is exactly the kind
  of ancestor `findClipBoundaryLeft()` now detects (`overflow: auto`
  sets both `overflow-x`/`overflow-y` to `auto`).

## v4.12.5 -- Custom Refine Instruction Box

### Request

User, on the Book Summary Refine panel: *"On refine summary - can you
have a custom box where I can say make it dramatic or sad etc"* -- the
5 preset `RefineFocus` chips (Improve Clarity / Add Vivid Imagery /
Tighten & Trim / Age-Appropriate Tone / Ground in the Symbol) don't
cover arbitrary tonal directions.

### Design

Added a free-text instruction input beneath the preset chip row,
rather than growing the preset taxonomy indefinitely. The custom path
reuses the exact same grounding shape as every preset rewrite -- both
now flow through a shared `buildBriefParts()` helper in
`bookSummaryCoPilot.ts`, so a custom instruction like "make it more
dramatic" is grounded in the same real fields (Hero/Concept/Learning
goal/Age) as a preset "Improve Clarity" rewrite, just with a different
instruction sentence.

### Implementation

- `bookSummaryCoPilot.ts` -- extracted `buildBriefParts(instructionSentence, context)`
  from `buildBookSummaryRefineBrief()`; added
  `buildBookSummaryCustomRefineBrief(instruction, context)`, which
  frames the free-text instruction as `Apply this specific direction:
  "${trimmed}."` and reuses the same grounding lines.
- `BookSummaryCoPilot.tsx` -- unified the preview state shape from
  `{ text, focus }` to `{ text, label }` so both the preset-chip path
  and the new custom path render through one preview UI (preset shows
  `focusLabel(focus)`, custom shows the quoted instruction text). Added
  `customInstruction` state, a text input + "Apply" button below the
  focus chips, and a `refineCustom(instruction)` handler mirroring the
  existing `refine(activeFocus)` handler (same busy/error/AI-status
  gating, same `generateAiDraft()` call, just a different brief
  builder). Enter key in the input triggers the same action as
  clicking "Apply".
- `BookSummaryCoPilot.css` -- added `.book-summary-copilot-custom`
  (bordered-top section), `-label`, `-row`, `-input` rules, reusing
  existing spacing/radius/border tokens.

### Files changed

- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/bookSummaryCoPilot.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/BookSummaryCoPilot/BookSummaryCoPilot.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/BookSummaryCoPilot/BookSummaryCoPilot.css`

### Declined, with reasons

- **Free-text instruction on other Co-Pilots** (Title/Opening/Dialogue/
  Refine in `LivingStoryCanvas`) -- declined for this release; the
  user's request was specific to Book Summary Refine. The same
  `buildBriefParts()`-style pattern would generalize cleanly if
  requested for the other panels later.

### Verification

- `npx tsc -b --force` (frontend) -- clean, zero errors.
- Confirmed the preview state unification doesn't change preset-path
  behavior: `focusLabel(activeFocus)` still renders for chip-triggered
  refinements, only the state field name changed (`focus` -> `label`,
  computed once at call time instead of stored as the raw enum).

## v4.12.6 -- Centered, Content-Sized Refine Panel

### Request

Screenshot of the Book Summary Refine preview showing a long refined
paragraph clipped inside the small anchored popover, requiring an
internal scroll to read, with the message: *"Make the summary card
centered and dynamically fit to the summary so the user can read it
comfortably."*

### Root cause

`FieldCoPilot`'s panel (shared by every field-level Co-Pilot) is a
small popover anchored beside its trigger: fixed `width: min(360px,
88vw)` and `max-height: 420px`. That's a reasonable size for the
preset focus chips or a short title suggestion, but a full refined
book synopsis is a paragraph or more of prose -- it doesn't fit, and
being pinned beside a trigger near the left edge of the writing column
leaves little room to grow anyway.

### Fix

Added an opt-in `centered` prop to `FieldCoPilot` rather than
resizing the shared popover for every consumer (which would change
Title/Opening/Dialogue/Refine's proven anchored feel for no reason).
When `centered`, the panel renders over a dim backdrop, fixed and
centered on screen (`position: fixed; top/left: 50%; transform:
translate(-50%, -50%)`), sized with `width: fit-content` capped at
`min(640px, 92vw)` / `max-height: 85vh` -- so it grows with the actual
refined text instead of a fixed small box, while still guarding
against overflowing the viewport on unusually long content (falls
back to the existing `overflow-y: auto` in that case). Clicking the
backdrop closes the panel, mirroring the existing click-outside
behavior. Wired `centered` onto the Book Summary Co-Pilot's
`FieldCoPilot` call only.

### Files changed

- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.tsx`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/FieldCoPilot/FieldCoPilot.css`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/BookSummaryCoPilot/BookSummaryCoPilot.tsx`

### Declined, with reasons

- **Making `centered` the default for all `FieldCoPilot` consumers**
  -- declined; Title/Opening/Dialogue/Refine's suggestions are short
  and read fine in the existing anchored popover next to the field
  they affect -- switching those to a centered modal would lose that
  spatial context for no benefit, so `centered` stays opt-in.

### Verification

- `npx tsc -b --force` (frontend) -- clean, zero errors.
- Confirmed the `centered` branch skips the `growRight`/clip-boundary
  measurement entirely (irrelevant once the panel is screen-centered
  via `position: fixed`, not anchored to the trigger).
- Confirmed the v4.12.1/v4.12.4 anchored-popover path (used by every
  other `FieldCoPilot` consumer) is unchanged when `centered` is
  omitted (defaults to `false`).

## v4.13.0 -- Blueprint Alignment

### Request

Full PRD (user's label "v4.12.1" -- corrected to v4.13.0 since v4.12.1
through v4.12.6 were already used earlier in this session for
unrelated work). Core ask: editing the Book Summary, Learning Goal,
audience, Hero, or Concept currently never touches the Scene
Blueprint -- the two can silently drift apart with no way to notice
or reconcile short of manually re-reading every scene. Requested: a
non-blocking drift banner ("The story vision has changed. Review how
this affects the scene blueprint."), an AI-driven per-scene impact
review classifying each scene as Still Aligned / Needs Refinement /
New Idea Strongly Supported with per-scene actions (Keep, Update
Purpose, Update Summary, Regenerate Scene, Edit Manually), three
alignment modes (Preserve My Story / Adapt Scenes to Summary / Rebuild
Blueprint), a free-text "preserve X, improve Y" instruction path,
recoverable version history, and a closing principle: *"The Book
Summary defines the promise of the story. The scenes fulfill that
promise. The platform should help keep them aligned without ever
taking control away from the author."*

### Design decisions

- **New bespoke AI capability, not the generic `/api/ai/draft`
  endpoint.** That endpoint's tool schema is hard-coded to a `Scene`
  shape (name/summary/book/participants/concepts/rationale) that
  can't carry per-scene status/reasoning/revision fields. Instead,
  following the same precedent as `generate_blueprint()`, added a
  wholly new `align_blueprint()` method to `StoryArchitectService`
  with its own system prompt and Anthropic tool schema. "Honest
  computed, never fabricated" -- the classification and every proposed
  revision are real model output, not client-side heuristics.
- **Single AI call services three UI surfaces.** `align_blueprint()`
  returns, per scene, both a classification (`aligned` /
  `needs_refinement` / `strongly_supported`) and an optional revision
  (`revised_narrative_purpose` / `revised_educational_purpose` /
  `revised_summary`). The classification list, the per-scene quick
  actions (Update Purpose/Update Summary/Regenerate Scene each apply a
  different subset of those three fields), and the comparison text all
  read from this one response -- no redundant round trips.
- **"Rebuild Blueprint" reuses `generateStoryBlueprint()`.** Rather
  than a second bespoke endpoint, `buildRebuildBrief()` synthesizes a
  Vision-stage-style brief from the current vision fields and calls
  the existing blueprint-generation endpoint, then presents an
  added/removed/kept diff (`diffScenes()`, matched by title) before
  anything is applied.
- **Never silent, precisely defined.** `lastAlignedVision` (a
  `VisionSnapshot`) tracks what the scenes were last deliberately
  aligned to. The drift banner shows whenever the *live* vision
  differs from it. Only whole-vision resolutions clear it: "Keep
  Scenes As They Are" on the banner, "Finish Review" / "Keep Current
  Blueprint" / "Apply All" inside the review panel, and Rebuild's
  "Apply All". Individual per-scene actions (Update Purpose, Update
  Summary, Regenerate Scene, Keep Current Scene, Edit Manually) do
  *not* clear it and do *not* close the review panel by themselves --
  the author can work through scenes one at a time and the banner
  stays honest about anything still unresolved. Closing the panel via
  the X or backdrop leaves the banner exactly as it was; an
  alternative auto-dismiss-on-close was considered and rejected as
  quietly defeating the PRD's "never silent" principle.
- **Recoverability via in-memory session history, not a new backend
  store.** Every scene-mutating alignment action (per-scene apply,
  Apply All, Rebuild's Apply All) snapshots the *pre-change* vision +
  scenes into `alignmentHistory` (capped at 5 entries) before applying
  anything, so "Restore" always returns to exactly what existed right
  before that action.

### Implementation

- **Backend** (`apps/studio/backend/`): `StoryAlignmentVision`,
  `StoryAlignmentSceneInput`, `StoryAlignmentRequest`,
  `StoryAlignmentSceneResult`, `StoryAlignmentResponse` Pydantic
  models (`app/models/story_architect.py`); `ALIGNMENT_SYSTEM_PROMPT`,
  `_alignment_tool_schema()`, `_describe_vision()`,
  `_build_alignment_user_message()`, and `align_blueprint()`
  (`app/services/story_architect_service.py`); new
  `POST /api/story-architect/align` endpoint mirroring the existing
  503/502 error-handling pattern (`app/routers/story_architect.py`).
- **Frontend types + client** (`api/storyArchitect.ts`):
  `StoryAlignmentVision`, `StoryAlignmentSceneInput`, `AlignmentMode`,
  `SceneAlignmentStatus`, `StoryAlignmentRequest`,
  `StoryAlignmentSceneResult`, `StoryAlignmentResponse`, and
  `alignStoryBlueprint()`.
- **Pure helpers** (`blueprintAlignment.ts`): `VisionSnapshot`,
  `hasVisionDrifted()`, `toAlignmentVision()`,
  `toAlignmentSceneInputs()`, `buildRebuildBrief()`,
  `ALIGNMENT_MODES` / `alignmentModeLabel()` /
  `alignmentModeDescription()`, `statusLabel()` / `statusIcon()`,
  `SceneDiffEntry` / `diffScenes()`, `AlignmentHistoryEntry` /
  `MAX_ALIGNMENT_HISTORY` / `pushAlignmentHistory()`.
- **`BlueprintAlignmentBanner`** -- the calm, non-blocking nudge
  described in the PRD (`role="status"`, no modal, no forced
  interruption): "The story vision has changed. Review how this
  affects the scene blueprint." with "Review Scene Impact" and "Keep
  Scenes As They Are" actions.
- **`SceneImpactReview`** -- the full review panel (fixed, centered
  overlay, wider than `FieldCoPilot`'s popovers, modeled on
  `StoryPreview`'s overlay pattern): mode selector (Preserve My
  Story / Adapt Scenes to Summary) plus a free-text "write your own
  direction" instruction box, an Assess Impact trigger with the same
  `AiStatusResponse`-driven unavailable/error states used elsewhere in
  Story Architect, a per-scene classification list with status
  icon/label, reasoning, a current-vs-proposed comparison, and the
  five per-scene actions from the PRD (Ignore folds into "Keep Current
  Scene" -- see Declined below), a footer (Apply All / Keep Current
  Blueprint / Finish Review once every affected scene has been
  individually resolved), a separate Rebuild Blueprint sub-flow with
  an added/removed/kept diff list, and a Version History section
  listing `AlignmentHistoryEntry` entries with Restore.
- **`StoryArchitectWorkspace.tsx` wiring**: `lastAlignedVision` state
  (set on `handleGenerate()` success, alongside resetting
  `alignmentHistory`), a `liveVision` memo built from the live vision
  fields, `visionDrifted` via `hasVisionDrifted()`, `alignmentReviewOpen`
  state, `alignmentHistory` state, the banner rendered above the
  Storyboard card only in `layoutMode === "storyboard"` when
  `scenes.length > 0 && visionDrifted`, the review panel rendered
  conditionally at the workspace root, and handler functions
  (`handleKeepScenesAsIs`, `handleFinishAlignmentReview`,
  `handleAlignmentApplyScenes`, `handleRebuildApply`,
  `handleAlignmentEditManually`, `handleRestoreAlignmentHistory`) that
  apply patches via the existing `updateScene()` helper, push
  `alignmentHistory` snapshots, and update `lastAlignedVision` per the
  never-silent rule above. "Edit Manually" hands off to the existing
  Focus writing layout (`setManualLayoutOverride("focus")`) rather
  than inventing a second editing surface.

### Files changed

- `apps/studio/backend/app/models/story_architect.py`
- `apps/studio/backend/app/services/story_architect_service.py`
- `apps/studio/backend/app/routers/story_architect.py`
- `apps/studio/frontend/src/api/storyArchitect.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/blueprintAlignment.ts`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/BlueprintAlignmentBanner/BlueprintAlignmentBanner.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/BlueprintAlignmentBanner/BlueprintAlignmentBanner.css`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/SceneImpactReview/SceneImpactReview.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/components/SceneImpactReview/SceneImpactReview.css`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`

### Declined, with reasons

- **Automatic new-scene insertion for "New Idea Strongly Supported"
  scenes.** The PRD's example ("Scene 4 -- The Arrow Bird Returns")
  implies the AI can suggest wholly new scenes, not just revise
  existing ones. `align_blueprint()`'s tool schema classifies and
  revises the author's *existing* scene set only. Proposing net-new
  scenes the author never wrote crosses from "help realign" into
  "write for the author," which conflicts with the platform's
  "honest computed, never fabricated" and author-control principles
  more directly than revising an existing scene does. Declined for
  this release; "Rebuild Blueprint" already covers the case where the
  author wants a fresh scene set generated from the updated vision.
- **Full two-pane "Current Blueprint | Proposed Alignment" rich diff
  view** for the Preserve/Adapt modes (only Rebuild gets a diff list).
  The per-scene current-vs-proposed comparison inside each scene card
  already surfaces the same information without a second, heavier
  page-level view; a dedicated two-pane diff was judged as UI weight
  the PRD's underlying acceptance criteria (review before accept,
  never silently overwritten) don't strictly require.
- **Checkbox-based bulk multi-select ("Apply Selected Changes")**
  distinct from "Apply All." The per-scene action buttons already let
  an author selectively resolve scenes one at a time (each click is
  its own explicit choice); a separate selection-then-bulk-apply UI
  would duplicate that without adding new capability, given "Apply
  All" already skips any scene an author has individually resolved.
- **Durable, cross-session version history.** `AlignmentHistoryEntry`
  is session-scoped (component state, capped at 5), not persisted to
  the backend. The PRD's "previous versions remain recoverable"
  criterion is satisfied within a working session; persisting scene
  history across app restarts would need a real backend versioning
  store, out of scope for this release.
- **"Changed order" comparison for Preserve/Adapt modes.** `diffScenes()`
  computes `changedOrder` generically, but it's only surfaced for the
  Rebuild diff list -- Preserve/Adapt never reorder scenes (they only
  revise purpose/summary in place), so the field would always read
  `false` there.
- **User's version label.** The PRD text called this "v4.12.1 --
  Blueprint Alignment," but v4.12.1 through v4.12.6 were already used
  earlier in this session for unrelated fixes (custom refine
  instruction box, centered refine panel). Shipped as v4.13.0, the
  actual next available version.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- caught one real issue
  (`resultFor` declared but never read in `SceneImpactReview.tsx`,
  dead code left over from an earlier draft where scene lookup was
  planned differently) -- removed, then clean.
- `npx tsc -b --force` -- clean, zero errors, after clearing stale
  `tsconfig.app.tsbuildinfo` / `tsconfig.node.tsbuildinfo` (a prior
  incremental-build cache was reporting two phantom errors in
  unrelated, unmodified files -- `StoryStudio.tsx` and
  `GalaxyLibrary.tsx` -- that a direct `tsc -p ... --noEmit` run
  against the same source proved were not real; both files are
  untouched by this release per `git status`).
- Confirmed the eight acceptance criteria: editing the Book Summary
  never mutates `scenes` (unchanged from pre-existing behavior, still
  only `setSummary()`); drift is detected via `hasVisionDrifted()`
  comparing `lastAlignedVision` to the live vision fields; the review
  panel requires an explicit "Assess Impact" click before any AI call
  runs; Preserve/Adapt modes plus the custom-instruction path all
  route through the same real backend classification; `alignmentHistory`
  + Restore make prior scene sets recoverable within a session; no
  scene patch is ever applied outside an explicit per-scene action or
  Apply All click; Book Summary/Learning Goal/audience/Hero/Concept
  and scenes can be intentionally realigned via any of the three
  modes or Rebuild; `tsc -b --force` passes cleanly.

## v4.13.1 -- Story Vision Brief Field Fixes

### Request

User-reported bug via screenshot of `/stories`, AI Story Architect
Story Vision stage: (1) a raw backend validation error rendered
inline -- "brief: String should have at most 2000 characters" -- and
(2) explicit text, "still issue - the box is not dynamically
expanding to fit the text," referring to the "What's this story
about?" textarea not growing to fit pasted/typed content (forcing an
internal scroll instead). The "still" implies this was previously
flagged and remained unresolved.

### Root cause

Two independent causes behind the same field:

1. The Story Vision brief `TextArea` never had the shared component's
   existing `autoGrow` prop set (`apps/studio/frontend/src/components/ui/TextArea/TextArea.tsx`
   already supports it, and it's already used elsewhere in this same
   codebase -- the Book Summary field, since v4.11.3). It simply
   defaulted to `false` here, so the field stayed fixed-height with
   an internal scrollbar instead of growing.
2. `StoryBlueprintDraftRequest.brief` (the model backing
   `POST /api/story-architect/blueprint`) had `Field(max_length=2000)`
   -- too small for a pasted multi-paragraph vision -- and a
   too-long paste surfaced only as a raw Pydantic validation-error
   string in the UI after clicking "Ground & Propose Blueprint,"
   rather than as a client-side guard visible before submit.

### Fix

- Set `autoGrow` on the brief `TextArea` so it grows with its
  content, matching the Book Summary field's existing behavior.
- Raised `StoryBlueprintDraftRequest.brief`'s `max_length` from 2000
  to 8000, and added a matching frontend `BRIEF_MAX_LENGTH = 8000`
  constant (with a code comment cross-referencing the backend field
  so future changes to one prompt updating the other).
- Added a live character counter beneath the field
  (`N / 8,000`, switching to a danger color past the limit) and
  gated the "Ground & Propose Blueprint" button's `disabled` state
  on `brief.length > BRIEF_MAX_LENGTH`, so an over-limit paste is
  visible and blocked before submit instead of surfacing only as a
  backend error afterward.

### Files changed

- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.css`
- `apps/studio/backend/app/models/story_architect.py`

### Declined, with reasons

- **Raising the cap further than 8000, or removing it entirely.** A
  hard ceiling still protects the AI grounding call from unbounded
  input; 8000 characters is roughly 4x the old cap and comfortably
  covers a pasted multi-paragraph vision without inviting unbounded
  prompt sizes.
- **Applying the same `autoGrow` + counter treatment to other fields
  on this screen.** Only the brief field was reported and shown in
  the screenshot; other Story Vision fields (Hero, Concept, audience
  selectors) aren't free-text paragraphs and don't share this
  failure mode.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean, zero errors
  (stale `.tsbuildinfo` cleared first).
- `python3 -c "import ast; ast.parse(...)"` against
  `story_architect.py` -- confirms the edited backend file is still
  syntactically valid (the real backend venv is unusable in this
  sandbox, per the session's established backend-verification-limits
  workaround); confirmed `max_length=8000` is present via regex
  match on the `Field(...)` call.

## v4.14.0 -- Story Mission Control

### Request

Full PRD titled "Story Mission Control / Start with the author's
intent, not the platform's internal tools." The Stories nav item
currently opens directly into whatever Book/Scene/Galaxy/Architect
state was last selected in the session -- confusing when the
author's actual intent is simple ("I want to write a new story about
Vector"). Requested: an intent-first landing page asking "What would
you like to do today?" before routing into the correct workflow,
across 15 detailed tasks -- a new Stories landing route with no
auto-restore of prior state, a Start-a-New-Story card (Build with AI
/ Start Blank), hero-first creation via a Hero selector,
natural-language intent routing (hero/continuation detection), a
Continue Writing resume card, a separate Continue Drafts area, Browse
Story Library moved behind an explicit action, removal of stale
context leakage, a single shared `StoryEntryIntent` type all entry
routes consume, fresh AI Story Architect sessions with no inherited
state, a "Write a Story" entry point from the Hero Command Deck, one
primary action per card, minimal calm visual design, an
empty/first-time experience, and preservation of every existing
workflow (Story Architect generation, Blueprint lifecycle, Alignment,
Living Story Canvas, Galaxy classification, Co-Pilot, Canon
publishing, Book/Scene schemas) untouched.

### Root cause

Not a bug -- a missing entry surface. Code reading (not guessing)
confirmed `StoryStudio`'s own local component state (query,
`architectOpen`, `coverOpen`, etc.) already resets safely on every
nav-away/nav-back, because `StudioRouter`'s `switch(activeSection)`
returns a different component instance per section and fully
unmounts/remounts `<StoryStudio>` each time. The actual "leakage" is
exclusively global `StudioContext` state: `selectedId`/`selectedEntity`
(session-scoped) combined with `selectedStory`'s
`filteredStories[0]` fallback -- literally "silently open the first
Book in the list" -- plus `activeBookId` (localStorage-persisted,
previously only surfaced as a dismissible "Continue where you left
off?" banner, not an auto-navigation). Story Architect sessions were
also already mostly fresh (its whole tree is gated behind local
`architectOpen` state, so React destroys brief/heroId/blueprint state
between sessions) except for one real gap: `initialHeroId`'s
inference could still pull from a stale `selectedStory`, and there
was no `initialBrief` prop to carry a Mission Control idea box's text
forward at all.

### Design decisions

- **`StoryEntryIntent` discriminated union (PRD Task 9), in a new
  `storyMissionControl.ts` module.** `{ type: "continue-writing",
  bookId, sceneId? } | { type: "new-with-ai", heroId?, prompt? } |
  { type: "new-blank", heroId? } | { type: "continue-draft", draftId }
  | { type: "browse-library" }`. `<StoryMissionControl>` only ever
  emits this shape via a single `onIntent` callback; `StoryStudio`
  owns the one dispatcher (`handleMissionControlIntent`) that
  translates it into this Studio's existing selection/creation
  primitives (`selectEntity`, `onCreateStory`, `onCreateStoryForHero`,
  `setArchitectOpen`). Neither side reaches into the other's
  internals.
- **Three-state sentinel (`string | null | undefined`) for
  `pendingArchitectHeroId` / `pendingArchitectBrief`, not a plain
  `string | null`.** `undefined` means "the Architect was opened the
  old way (the toolbar's own '+ AI Story Architect' button) -- use
  the existing selection-inferred `initialHeroId` logic below."
  `null` or a real id means "Mission Control opened this session
  explicitly -- use this value verbatim, no fallback inference at
  all." This was a deliberate self-catch during design: a naive
  `pendingArchitectHeroId ?? (legacy fallback)` would only
  short-circuit on `null`/`undefined`, but Mission Control's "Build
  with AI" with no hero chosen legitimately produces `heroId: null`
  -- which `??` would treat as "fall through to legacy inference,"
  silently re-introducing the exact stale-`selectedStory` leakage
  this whole feature exists to fix. The explicit
  `pendingArchitectHeroId !== undefined ? pendingArchitectHeroId :
  (legacy expression)` check avoids that.
- **`missionControlDismissed` is local `StoryStudio` state, starting
  `false` on every mount, flipped `true` only by
  `handleMissionControlIntent`.** Because this Studio already fully
  remounts on nav-away/nav-back (see Root Cause), starting `false`
  every time is sufficient for "no auto-restore of prior state"
  (Task 1/8) without needing any new persistence or reset plumbing --
  the existing router behavior does the resetting for free. The
  landing gate sits between the existing `architectOpen` check and
  the normal `ForgeLayout` return, so an in-progress Architect
  session always wins over Mission Control reappearing, and once an
  intent is chosen this Studio behaves exactly as it always has for
  the rest of the session.
- **"Browse Story Library" (Task 7) is just "dismiss Mission Control
  with no other side effect."** The existing `ForgeLayout` (library
  sidebar + canvas) is already the full story library browsing
  experience; Task 7 only asked to move it behind an explicit action,
  not rebuild it.
- **Continue Writing / Continue Drafts reuse the existing resume
  machinery, not new persistence.** `resolveContinueWritingCard()`
  and `resolveDrafts()` (new, in `storyMissionControl.ts`) are pure
  functions over `resolveResumeTarget()`'s existing `activeBookId`
  resolution (v4.5.0) and real `Book.status` field -- no new state
  written to Canon or localStorage. `resolveDrafts()` filters to real
  Books with a `status` field present and not `CANON`; against this
  Foundation's actual 4 Books (all `status: CANON`), the Drafts
  section correctly renders as hidden -- an honest empty state, not a
  bug, confirmed by reading `knowledge/books/*/entity.yaml` directly.
- **Natural-language parsing (Task 4) deliberately narrow.**
  `parseStoryIdea()` resolves exactly two things by exact
  case-insensitive substring match against real Canon names: a hero
  (only when *exactly one* real Character's name appears in the
  text -- zero or multiple matches stay `null` rather than guessing,
  with the visible Hero chip row serving as the correction UI, not a
  second confirm dialog), and a "continue" target (only when the word
  "continue" appears *and* one existing Book's exact title appears).
  Concept/audience/tone are never extracted here -- there is no
  reliable non-AI way to do that without fabricating a match, and
  Story Architect's own Vision stage already asks for all three
  explicitly right after this screen.
- **No fabricated "last edited" times or "trending" hero ranking.**
  Consistent with `livingWorkspaceProfile.ts`'s documented v4.5.0
  precedent -- `CanonEntity` carries no modification timestamp
  anywhere in this Foundation. The Continue Writing card's position
  line uses the real last-resolved scene number/title (via a
  one-off, non-global `Numeria.story.relationships(bookId)` fetch) or
  an honest "Ready for its next chapter" fallback; the Hero chip row
  is plain alphabetical order, the only honest ordering this Canon
  supports.
- **"Start Blank" with a chosen Hero reuses the existing v3.9.1
  hero-context creation path**, not new machinery.
  `onCreateStoryForHero` (built for CharacterStudio's Hero Command
  Deck) was already fully wired from `StudioApplication.tsx` through
  `StudioRouter.tsx` into `<CharacterStudio>` -- it just wasn't being
  passed to `<StoryStudio>`. Threading it through was a two-line
  addition (`StoryStudioProps` + the `case "stories"` JSX in
  `StudioRouter.tsx`), not a new creation flow.

### Fix / Implementation

- New `storyMissionControl.ts`: `StoryEntryIntent`,
  `resolveContinueWritingCard()`, `resolveDrafts()`,
  `resolveFeaturedHeroes()`, `parseStoryIdea()`.
- New `components/StoryMissionControl/StoryMissionControl.tsx` +
  `.css`: the landing card itself -- idea textarea (auto-grow),
  parsed-hero detection badge, Hero chip row with "choose another
  hero" expand-to-select, Continue Writing card (only when a real
  resumable Book exists), Build with AI / Start Blank actions, Browse
  Story Library ghost action, and a conditional Drafts list.
- `StoryArchitectWorkspace.tsx`: added `initialBrief?: string | null`
  prop, seeded into the existing `brief` state alongside the existing
  `initialHeroId` handling -- fully editable either way, nothing
  written to Canon until "Approve & Publish," same as always.
- `StoryStudio.tsx`: `onCreateStoryForHero` prop threaded through;
  `pendingArchitectHeroId` / `pendingArchitectBrief` sentinel state;
  `missionControlDismissed` state; `handleMissionControlIntent()`
  dispatcher; the Mission Control render gate (after `architectOpen`,
  before the normal `ForgeLayout` return); `<StoryArchitectWorkspace>`
  invocation updated to the sentinel-based `initialHeroId` expression
  plus the new `initialBrief`, resetting both sentinels on close.
- `StudioRouter.tsx`: `onCreateStoryForHero={onCreateStoryForHero}`
  added to the `case "stories"` block (the prop already existed on
  `StudioRouterProps` and was already reaching `<CharacterStudio>`).

### Files changed

- `apps/studio/frontend/src/studios/StoryStudio/storyMissionControl.ts` (new)
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryMissionControl/StoryMissionControl.tsx` (new)
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryMissionControl/StoryMissionControl.css` (new)
- `apps/studio/frontend/src/studios/StoryStudio/components/StoryArchitect/StoryArchitectWorkspace.tsx`
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.tsx`
- `apps/studio/frontend/src/app/StudioRouter.tsx`

### Declined, with reasons

- **Task 11, "Write a Story" entry point from the Hero Command
  Deck.** CharacterStudio's Hero Command Deck already has a primary
  Story Forge action (`onCreateStoryForHero`, v3.9.1) that opens
  directly into a hero-attached manuscript -- a second, differently
  labeled entry point into the same destination would be a
  duplicate control on an already-dense screen, not a missing
  capability. The v4.14.0 work instead made sure that path and
  Mission Control's own hero-context "Start Blank" both terminate at
  the same real creation primitive.
- **Task 2's "confirmation screen" as a separate full-screen step
  between intent detection and Story Architect.** The featured-hero
  chip row plus the "Detected from your idea" badge on the same card
  already surface and let an author correct the parsed intent inline
  before either action button is pressed -- an extra confirmation
  screen would be a second click for the same correction the chip row
  already offers for free.
- **Concept/audience/tone extraction in `parseStoryIdea()`.** No
  reliable non-AI signal exists in this Foundation's Canon to
  extract these honestly from free text; Story Architect's own Vision
  stage already asks for all three explicitly immediately after this
  screen, so duplicating a guess here would risk contradicting what
  the author states one screen later.
- **Persisting in-progress AI Story Architect sessions as visible
  "Drafts."** Nothing persists a blueprint before "Approve & Publish"
  writes the real Book, Scenes, and relationships to Canon -- there
  is no honest data source for a "Blueprint, N scenes" draft row
  before that point. `resolveDrafts()` only surfaces real,
  Canon-persisted Books with a non-`CANON` status.
- **A cross-domain "Create" hub spanning Characters/Worlds/Books
  beyond Stories.** Explicitly out-of-scope "Future Direction" in the
  PRD itself -- this release stays scoped to the Stories nav item.
- **Rewriting Story Architect generation, Blueprint lifecycle,
  Alignment, Living Story Canvas, Galaxy classification, Co-Pilot, or
  Canon publishing (Task 15).** All explicitly named in the PRD as
  workflows to preserve untouched; v4.14.0 only adds a new entry
  surface in front of them plus two additive props
  (`initialHeroId`'s sentinel-safe wiring and the new
  `initialBrief`) on the one component that needed them.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean, zero errors
  (stale `.tsbuildinfo` cleared first).
- `npx tsc -b --force` -- clean, zero errors.
- Real-data check against this Foundation's actual Canon: all 4 real
  Books currently `status: CANON`, confirming the Drafts section
  correctly renders hidden (honest empty state, not a bug); "Vector"
  (the PRD's own recurring example) resolves to a real Character
  (`NUM-CHR-000012-vector`), confirming `parseStoryIdea()`'s hero
  detection has real data to match against.

## v4.14.1 -- Living Story Mission Control

### Request

Full PRD titled "v4.14.1 -- Living Story Mission Control," posted
alongside a screenshot of the just-shipped v4.14.0 landing page. The
user praised v4.14.0's intent-first direction but said the screen
"doesn't yet inspire" and "still feels like a form" -- the stated
vision: Numeria should feel like "Apple, Pixar, and ChatGPT combined,"
and "before asking the author to write, inspire them to create." 15
tasks: a rotating Living Welcome greeting; a Featured Hero of the Day
spotlight with a one-click "Write a Story" action; an AI Inspiration
Carousel of curated idea prompts; Rich Hero Selection (visual cards
with portrait/symbol/domain color/description, replacing plain
chips); an enriched Continue Writing card; Story Goals (checkbox
selector); Audience shown upfront instead of hidden; Story Type
(creative genres + enterprise categories); an "AI Conversation Mode"
mic control; a Recently Created heroes strip; a "Living Universe"
ambient background reflecting the selected hero; a one-screen layout
with a specified section order; Smart Intent Recognition spanning
both bedtime-story and corporate-compliance examples; an Enterprise
Learning Expansion (Learning Domains: Education/Corporate/
Healthcare/Finance/Legal/Manufacturing/Energy/Government); and small
delight touches (hero smiles, AI "thinking" copy, book-opening
transition). Closing "Future Vision": this screen should become the
creative front door for every future platform built on Numeria
Forge, spanning children's math stories through FDA compliance
training and AI coaching simulations.

### Design decisions

Scoped to a Core Release, per this session's standing convention.
Kept every task that has a real, honest data source in this
Foundation's Canon and fits the existing math-storytelling
architecture; declined or narrowed everything that would require
fabricating data or building new backend infrastructure this release
doesn't include (full list below).

- **No fabricated hero quotes.** Real Character `role`/`summary`
  Canon fields already read like the PRD's own worked example
  (Vector's real `role: Guardian of Direction and Magnitude` nearly
  matches the PRD's "Guardian of Direction") --
  `resolveHeroTagline()` uses them verbatim instead of inventing
  first-person dialogue. Real-data check: all 19 real Characters have
  a non-empty `role`; 18 of 19 also have `summary` as a fallback.
- **No fabricated "% complete" for Continue Writing.** Confirmed
  (again) that no persisted Scene in this Canon carries a
  draft/progress field -- a Scene is only ever written to Canon at
  publish time, so it is always 100% "complete" by definition. The
  card is enriched visually (hero portrait) instead of numerically.
- **Featured Hero of the Day, deterministic by real calendar date.**
  This Canon carries no popularity/"trending" signal, so the daily
  rotation is a deterministic `Math.floor(now/86400000) % heroes.length`
  pick over all real Characters (sorted by id for stability) --
  never `Math.random()`, so a page refresh mid-session shows the same
  hero it just showed. Prefers the real hero behind whatever Book the
  author is already resuming (the same `resumeBook` Continue Writing
  already resolves) as an honest "recent activity" signal first.
- **Story Goals / Audience / Story Type fold into the free-text
  brief, not a new backend field.** Confirmed
  `StoryBlueprintDraftRequest` is only `{brief, hero_id}` -- no
  structured field exists to bind these selections to. A new
  `buildEnrichedPrompt()` helper composes a visible prefix ("Audience:
  ...", "Story type: ...", "Emphasize: ...") ahead of the author's own
  idea text, so the selections are never hidden metadata -- they're
  right there in the same brief Story Architect's Vision stage reads
  and the author can edit further.
- **Story Type and Audience scoped to this Foundation's actual
  domain.** Kept the PRD's math-storytelling genres (Adventure/
  Mystery/Comedy/Fantasy/Sci-Fi/Historical) and age/grade bands
  (Ages 5-7 through College). Declined the PRD's enterprise half of
  each list (Corporate Training/Healthcare/Leadership/Ethics/Safety/
  Compliance as a Story Type; Corporate Training as an Audience) --
  see Enterprise Learning Expansion below.
- **"Living Universe" scoped to the existing 8-domain-family flat
  wash, not 19 bespoke per-hero animations.** Reused
  `signatureEffectFamily()` (v3.8.0/v3.9.0's own precedent) driven off
  a Character's real `mathematical_domain` field (a plain tag list on
  the Canon record itself, e.g. Vector's `[vectors, direction,
  magnitude, physics]`) -- no new DNA fetch needed just to tint the
  page background. New `resolveHeroAtmosphereFamily()` helper.
- **"AI Conversation Mode" scoped to plain voice dictation.** A real
  conversational-AI brainstorming loop ("Should Vector already know
  direction, or discover it during the story?") needs stateful
  multi-turn backend infrastructure this release doesn't build.
  Implemented instead: a "🎙" dictate button using the same ambient
  `SpeechRecognition` shim v4.4.0 already declares, appending spoken
  text to the idea box -- honest plain dictation, not claimed as
  conversational AI.
- **Recently Created uses id-order, not fabricated timestamps.** No
  `created_at`/`modified_at` exists anywhere on `CanonEntity` (a gap
  this module already documented for v4.14.0's Drafts section).
  Character ids in this Foundation are assigned sequentially at
  creation (`NUM-CHR-000001`, `NUM-CHR-000002`, ...), so the numeric
  id suffix, descending, is the one real signal this Canon carries
  toward "recently created" -- documented in code as an honest
  approximation, not a real timestamp.
- **Declined: Enterprise Learning Expansion (Task 14) and the
  enterprise half of Story Type/Audience (Task 8/part of Task 7).**
  Building real Learning Domains (Corporate/Healthcare/Finance/
  Legal/Manufacturing/Energy/Government) that adapt terminology,
  assessment style, and learning objectives is a genuine new content
  domain this Foundation's Canon has zero data for today (every real
  Character, Concept, and Scene is math-education content) -- adding
  UI for domains with no real backing content would be the exact
  fabrication this codebase's conventions forbid. The PRD's own
  "Future Vision" section frames this as where the platform is
  *headed*, not a claim about today's Canon.
- **Declined: literal AI "I'm thinking..." copy while grounding
  Canon, and the "opens a book" loading transition (Task 15, partial).**
  Mission Control itself makes no AI calls -- those loading states
  belong to Story Architect's own generation flow (already covered by
  its existing loading UI) or the Living Story Canvas's book-opening
  transition (already shipped in v3.9.0's "Cinematic Book Transition").
  Duplicating them here would either be dishonest (claiming an AI call
  that hasn't started) or inconsistent (a second, different transition
  animation for the same conceptual moment).
- **"One Screen Experience" interpreted as one calm scrollable
  column, not a hard zero-scroll clamp.** Enforcing a literal
  never-scrolls guarantee across arbitrary viewport sizes and DPI
  would mean either hiding real functionality (Drafts, Recently
  Created) behind extra clicks or shrinking content until it's
  unreadable on smaller screens. Keeping the PRD's specified section
  order (Welcome -> Featured Hero -> New Story -> Continue Writing ->
  Need Inspiration -> Browse Library) does the honest version of the
  same goal: everything the PRD names appears in that priority order,
  in one column, with no forced multi-panel layout.
- **Hero smiles / symbol glows on selection (part of Task 15).**
  Declined as a distinct micro-interaction -- the existing
  `.story-mission-control-hero-card-selected` accent-tinted border/
  background state (this release) already gives the same "you picked
  this hero" feedback `HeroGridCard` provides everywhere else in
  Studio; a second, hero-specific animation would be a third visual
  language for the same fact.

### Fix

- `storyMissionControl.ts` -- new pure helpers: `resolveWelcomeGreeting()`
  (real time-of-day + real signed-in first name + a calendar-date-
  rotated inspirational subline), `resolveFeaturedHeroOfTheDay()`,
  `STORY_GOAL_OPTIONS`/`AUDIENCE_OPTIONS`/`STORY_TYPE_OPTIONS`,
  `buildEnrichedPrompt()`, `INSPIRATION_PROMPTS`,
  `resolveRecentlyCreatedHeroes()`, `resolveHeroAtmosphereFamily()`,
  `resolveHeroTagline()`.
- `StoryMissionControl.tsx` -- full redesign: a `HeroGridCard` shared
  component (real portrait via `resolveLibraryPortrait()` + real
  accent via `getEntityAccent()` + real tagline); a Living Welcome
  header wired to `useAuth()`; a Featured Hero spotlight `Card`; the
  hero chip row replaced by a rich `HeroGridCard` grid (one
  `buildLibraryEntityIndex()` scan, not a fetch per card); Continue
  Writing enriched with the hero's own portrait; Audience/Story
  Type/Story Goals compact pill rows; an AI Inspiration Carousel; a
  Recently Created hero strip; a "🎙" dictate button using the
  ambient `SpeechRecognition` shim; a per-domain-family ambient
  atmosphere class on the root element.
- `StoryMissionControl.css` -- new selectors for all of the above,
  including 8 `.story-mission-control-atmosphere-*` rules mirroring
  `StoryStudio.css`'s own atmosphere palette, a mic pulse animation,
  and reduced-motion overrides for both.

### Declined, with reasons

(See "Design decisions" above for the full reasoning behind each.)

- Enterprise Learning Expansion (Task 14) and the enterprise half of
  Story Type/Audience (Task 8, part of Task 7) -- no real Canon
  content exists for any non-math domain yet.
- Full conversational-AI "Talk to the Story Architect" brainstorming
  (Task 9) -- scoped to plain voice dictation; no stateful multi-turn
  AI backend exists in this release.
- Fabricated hero quotes/dialogue (Tasks 2, 4) -- real `role`/
  `summary` Canon text used instead.
- Numeric "% complete" for Continue Writing (Task 5) -- no persisted
  Scene ever carries a draft/progress field; enriched visually
  instead.
- Fabricated "last created" timestamps for Recently Created (Task 10)
  -- `CanonEntity` carries no `created_at`/`modified_at` anywhere;
  numeric id-order used as an honest, documented approximation.
- 19 bespoke per-hero "Living Universe" animations (Task 11) -- the
  existing 8-domain-family flat wash reused instead.
- Literal AI "I'm thinking..." copy and a second book-opening
  transition inside Mission Control itself (Task 15, partial) --
  Mission Control makes no AI calls of its own; those states already
  exist on the flows they belong to (Story Architect generation,
  Living Story Canvas).
- A hard zero-scroll "One Screen" clamp (Task 12) -- interpreted as
  one calm scrollable column in the PRD's specified section order
  instead, to avoid hiding real functionality on smaller viewports.
- A distinct hero-smile/symbol-glow selection animation (Task 15,
  partial) -- the existing accent-tinted selected-card state already
  covers the same feedback.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean, zero errors
  (stale `.tsbuildinfo` cleared first).
- `npx tsc -b --force` -- clean, zero errors.
- Brace-balance check on the new CSS (75 open / 75 close).
- className cross-check: every `story-mission-control-*` class used
  in the `.tsx` has a corresponding rule in the `.css` (the 4
  apparent gaps found by the automated diff are template-literal
  prefixes like `story-mission-control-atmosphere-${family}` and base
  `Card` className hooks with no own rule -- the same pattern the
  pre-existing v4.14.0 code already used for `.story-mission-control-continue`).
- Real-data check against this Foundation's actual Canon (19 real
  Characters): all 19 have a real `role` field (`resolveHeroTagline()`
  never falls through to an empty string in practice today); 17 of 19
  carry `mathematical_domain` as a real list (the other 2 correctly
  resolve to the `default` atmosphere family); a Python
  reimplementation of `resolveRecentlyCreatedHeroes()`'s id-suffix
  sort against the real `knowledge/characters/*/entity.yaml` files
  produced a stable, correctly-ordered top-3 (`NUM-CHR-000019`,
  `-000018`, `-000017`); the same reimplementation of
  `resolveFeaturedHeroOfTheDay()`'s date-seeded pick resolved to a
  real Character id for today's date, confirming the rotation logic
  has real data to select from.

## v4.14.2 -- Living Story Mission Control: Hierarchy & Density

### Request

Follow-up feedback on v4.14.1: "This is a strong improvement... the
screen now feels like a real creative front door." The next polish
should focus on hierarchy and density -- make Start a New Story the
dominant area; shrink the Featured Hero card ~20-25%; keep Continue
Writing visually secondary; collapse Audience/Story Type/Story Goals
into a compact "Story Setup" drawer after selection; show the
selected hero in one stronger summary ribbon ("Vector · -> · Linear
Algebra · Ages 8-10 · Adventure"); cap the hero grid at 4 cards with
"More Heroes" behind the rest; turn Recently Created into a compact
horizontal strip with labels below the portraits; demote Browse
Story Library to a small secondary link; keep the cinematic accents
without adding more sections. Target reading order: "1. What do you
want to create? 2. Who is it about? 3. Who is it for? 4. Build with
AI or start blank."

### Design decisions

Pure reprioritization of already-shipped v4.14.1 sections -- no new
data, no new backend calls, no new top-level sections (per the
request's own "avoid adding more sections").

- **Start a New Story becomes the one `emphasis="featured"` Card on
  the screen.** Every other Card (Featured Hero, Continue Writing)
  uses the default `emphasis="standard"` plus `padding="small"` --
  Card.tsx's own emphasis system already renders a featured Card with
  a larger title, roomier padding, and a firmer border/shadow than a
  standard one, so the hierarchy falls out of an existing, already-
  tested design-token contrast rather than a new one-off style.
- **Featured Hero shrunk via a real ~28% portrait reduction (72px ->
  52px) plus the removal of the separate "Featured Hero" eyebrow
  line**, not a fake CSS `transform: scale()` -- the card's real
  content footprint is smaller, not just visually compressed.
- **The hero summary ribbon reads its domain label off the *actively
  selected* hero, not the Featured Hero of the Day** -- it's meant to
  summarize what the author has chosen for *their* new story, which
  can (and often will) differ from today's spotlighted hero.
  `familyDisplayLabel()` is a small, honest label map over the
  already-real `signatureEffectFamily()` classification (itself
  derived from the Character's real `mathematical_domain` Canon
  field) -- not a new data source, just a human-readable spelling of
  one that already exists.
- **Story Setup starts collapsed.** Audience/Story Type/Story Goals
  are still exactly the same pill rows from v4.14.1, now behind a
  `🎛 Story Setup` toggle closed by default -- the ribbon line already
  surfaces the audience/story-type choice once made, so the drawer
  doesn't need to duplicate that as a permanently-visible summary.
- **Hero grid capped to 4 (`resolveFeaturedHeroes(entities, 4)`),
  "More Heroes" replaces "Choose another hero."** Same underlying
  `<select>` fallback from v4.14.1, just a lower initial card count
  and the requested label.
- **Recently Created restyled portrait-above/label-below** in a
  horizontal strip (`story-mission-control-recent-strip`/`-tile`),
  same 3 real heroes and the same honest id-order proxy from v4.14.1
  -- only the visual arrangement changed.
- **Browse Story Library demoted from a full-width ghost `Button` to
  a small plain-text link** at the very bottom of the screen, below
  Recently Created and above Drafts.
- **Continue Writing's reordering relative to Inspiration was
  already correct** in the shipped v4.14.1 code (Continue Writing
  already sits above "Need Inspiration"); this pass only reduces its
  visual weight (`padding="small"`, `variant="secondary"` on its
  Continue button) so the contrast with the now-featured New Story
  card reads clearly.

### Fix

- `storyMissionControl.ts` -- `FAMILY_DISPLAY_LABELS` +
  `familyDisplayLabel()` (human-readable spelling of the existing
  `SignatureEffectFamily` classification) and
  `buildHeroSummaryRibbon()` (composes the "Hero · -> · Domain ·
  Audience · Story Type" line, returning `null` until a hero is
  chosen).
- `StoryMissionControl.tsx` -- `HeroGridCard`'s `size` prop renamed
  `spotlight` -> `compact` (52px portrait, no card chrome); New
  Story Card given `emphasis="featured"`; Featured Hero and Continue
  Writing Cards given `padding="small"`; hero grid limit lowered to 4
  with "More Heroes" label; new hero summary ribbon rendered under
  the hero grid; Audience/Story Type/Story Goals wrapped in a
  `setupOpen`-gated `🎛 Story Setup` drawer; Recently Created markup
  restructured to portrait-above/label-below tiles; Browse Story
  Library changed from a `Button` to a small link-styled `<button>`.
- `StoryMissionControl.css` -- compact hero-card styles (borderless,
  smaller portrait); `.story-mission-control-ribbon` pill; Story
  Setup toggle + drawer spacing; recent-strip/-tile styles replacing
  the old recent-list/-chip styles; footer link styles replacing the
  old centered-Button browse styles.

### Declined, with reasons

- **A distinct "icon row" visual language for Audience/Story
  Type/Story Goals** (the request's "compact icon rows or a...
  drawer" -- alternative A) -- built the drawer (alternative B)
  instead, since inventing a new icon per pill option (18 total
  options across the three rows) would mean either fabricating icons
  with no real semantic backing or a large new icon-design pass out
  of scope for a density polish.
- **Reworking `parseStoryIdea()`'s hero-detection UI** (the
  "Detected from your idea" badge) -- left untouched; it already
  serves a different moment (before an explicit click) than the new
  ribbon (after one), and the two don't currently overlap in
  practice since the ribbon requires `activeHeroId`, which the
  detected-badge path also sets.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean, zero errors.
- `npx tsc -b --force` -- clean, zero errors.
- CSS brace-balance check (82 open / 82 close) and className
  cross-reference between the `.tsx` and `.css` -- the only 4
  apparent gaps are template-literal prefixes
  (`story-mission-control-atmosphere-${family}`,
  `story-mission-control-hero-card-${size}`) and base `Card`
  classNames with no own rule, the same pattern already present in
  v4.14.0/v4.14.1; no orphaned dead CSS classes found.
- Real-data check: a Python reimplementation of
  `familyDisplayLabel(resolveHeroAtmosphereFamily(...))` and
  `buildHeroSummaryRibbon()` against Vector's real
  `knowledge/characters/NUM-CHR-000012-vector/entity.yaml` (real
  `mathematical_domain: [vectors, direction, magnitude, physics]`)
  produced `"Vector · -> · Linear Algebra · Ages 8-10 · Adventure"`
  -- an exact match for the PRD's own worked example, confirming the
  ribbon's domain-label path is real and correct end to end.

## v4.14.3 -- Living Story Mission Control: Usability Pass

### Request

User feedback on the shipped v4.14.2 hierarchy/density pass, delivered
against a `frontend.pdf` screenshot of the live v4.14.2 state (not a
new mockup): "This is noticeably cleaner and closer to the right
balance ... A few refinements would make it feel even more polished,"
followed by 7 named items -- (1) the hero-selection dropdown still
said "No hero selected" even with the 4-card grid visible and a hero
already active, a redundant/contradictory pair of selection UIs; (2)
Featured Hero and Continue Writing both showed the same hero
(Detective Derivative), reading as a bug; (3) "Recently Created"
wasn't clearly labeled as heroes and didn't read as clickable; (4)
"Browse Story Library" needed a small affordance (icon/underline) to
read as an action rather than plain text; (5) the collapsed "Story
Setup" drawer showed no summary of what had already been chosen; (6)
hero cards needed a stronger selected state (accent border, glow,
checkmark); (7) the idea placeholder should adapt to the active hero's
name once one is chosen. Closing instruction, explicit and binding on
scope: "The next release should be a small usability pass, not another
redesign."

### Design decisions

- **Consolidate, don't add.** All 7 items are fixes to existing
  elements (the hero picker, the Featured Hero source, two labels, one
  toggle's text, one card's box-shadow, one placeholder string) -- no
  new sections, no new cards, matching the user's explicit scope
  constraint. The diff is confined to `storyMissionControl.ts` (two
  small additions), `StoryMissionControl.tsx` (targeted edits to
  existing JSX blocks), and `StoryMissionControl.css` (new rules
  layered onto existing selectors).
- **Item 1 -- ribbon *replaces* the picker, not alongside it.** The
  root confusion wasn't the dropdown or the grid individually; it was
  having both an empty-looking "No hero selected" `<select>` and a
  populated hero grid on screen at once, plus a *third*,
  always-rendered ribbon paragraph lower on the card repeating the
  same information a third way. Fixed by collapsing all of this to one
  rule: when `activeHeroId` is set, the hero section shows the ribbon
  (`buildHeroSummaryRibbon()`, reused unchanged from v4.14.2) plus a
  small "Change" link that clears `selectedHeroId` and reopens
  `showAllHeroes`; when nothing is active, the "More Heroes"/`<select>`
  pair is shown exactly as before. The previously-standalone
  `heroSummaryRibbon` paragraph below the hero section is removed --
  there is now exactly one place on the card that shows "who is
  selected."
- **Item 2 -- exclude, don't randomize.** The repetition traces
  directly to v4.14.1's original design choice: `resolveFeaturedHeroOfTheDay()`
  deliberately preferred the Continue Writing hero as an honest
  "recent activity" signal (see the v4.14.1 section above). That
  choice was right when Continue Writing didn't exist yet on screen,
  but wrong now that it sits a few inches below and shows the exact
  same hero. Rather than switching to a random/unrelated pick (which
  would lose the deterministic, explainable "featured hero of the
  day" property), the date-rotated candidate pool now explicitly
  *excludes* the Continue Writing hero when one exists and there's a
  real alternative -- so the two sections always disagree on hero when
  there's more than one Character in the Foundation, and a
  single-Character Foundation still gets a Featured Hero rather than
  an empty spotlight (verified against real data below).
- **Item 5 -- summary text, not a new field.** `buildStorySetupSummary()`
  composes the closed-drawer label purely from the author's own
  `selectedAudience`/`selectedStoryType`/`selectedGoals` state --
  `null` when nothing is chosen (the plain "Story Setup" label is
  enough on its own then), never a fabricated default.
- **Item 6 -- CSS only, no new markup beyond one conditional span.**
  The glow is a `box-shadow` ring in the hero's own accent color
  (`--hero-accent`, already threaded through from v4.14.0); the
  checkmark is a small absolutely-positioned badge rendered only when
  `selected` is true, requiring `position: relative` on the card
  itself (previously implicit, now explicit).

### Fix

- `storyMissionControl.ts`: `resolveFeaturedHeroOfTheDay()` rewritten
  to compute `continueHeroId` from `resumeBook` and exclude it from
  the date-rotated candidate pool (falling back to the full pool when
  there's only one Character total); new `buildStorySetupSummary(audience,
  storyType, goals)` helper appended, composing a `" · "`-joined
  summary string or `null`.
- `StoryMissionControl.tsx`: imported `buildStorySetupSummary`; added
  a conditional checkmark badge (`story-mission-control-hero-card-check`)
  to `HeroGridCard` when `selected`; made the idea `TextArea`'s
  `placeholder` adapt to `` `Describe ${activeHeroEntity.name}'s next
  adventure...` `` once a hero is active, falling back to the original
  generic copy otherwise; replaced the unconditional "More
  Heroes"/`<select>` block with a conditional: ribbon + "Change" link
  when `activeHeroId` is set, the original picker otherwise; removed
  the now-redundant standalone ribbon paragraph; computed `setupSummary`
  via `buildStorySetupSummary()` and appended it to the Story Setup
  toggle's closed-state label; renamed "Recently Created" to "Recently
  Created Heroes" and added a `title="Write a story with {name}"`
  attribute to each tile; added a book emoji prefix to "Browse Story
  Library".
- `StoryMissionControl.css`: `.story-mission-control-hero-card` gained
  `position: relative`; `.story-mission-control-hero-card-selected`
  gained a `box-shadow` glow in the hero's accent color; new
  `.story-mission-control-hero-card-check` badge styles; new
  `.story-mission-control-hero-selected-row` / `-hero-change` styles
  for the ribbon+Change pairing; `.story-mission-control-browse-link`
  gained `display: inline-flex` (icon spacing) and `text-decoration:
  underline` on hover; `.story-mission-control-recent-tile` gained
  padding, border-radius, and a `background` hover tint (previously
  only the avatar's border color changed on hover).

### Declined, with reasons

- **A full redesign of the hero-selection UX** (e.g. a modal picker,
  search box, or grid-only selection with no `<select>` fallback at
  all) -- out of scope per the user's own explicit instruction ("a
  small usability pass, not another redesign"); the existing
  `<select>` fallback for heroes beyond the initial 4 is left
  structurally unchanged, only its *coexistence* with the ribbon was
  fixed.
- **Randomizing or session-seeding the Featured Hero pick** -- would
  lose the honest, explainable "today's featured hero, deterministic
  by calendar date" property established in v4.14.1 for no benefit;
  excluding the Continue Writing hero from the existing date-rotated
  pool fully resolves the reported repetition without discarding that
  property.
- **A dedicated "hero of the day" badge or timestamp UI** -- not
  requested, and would require either a fabricated "featured until"
  time or new backend state; the fix is definitional (which hero gets
  picked), not presentational.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean, zero errors.
- CSS brace-balance check (87 open / 87 close).
- className cross-reference between the `.tsx` and `.css` -- the only
  4 apparent gaps are template-literal prefixes
  (`story-mission-control-atmosphere-${family}`,
  `story-mission-control-hero-card-${size}`) and base `Card`
  classNames with no own rule (`story-mission-control-continue`,
  `story-mission-control-spotlight`), the same pattern already present
  in v4.14.0/v4.14.1/v4.14.2; no orphaned dead CSS classes found.
- Real-data check: a Python reimplementation of the exact
  `resolveFeaturedHeroOfTheDay()` exclusion + date-rotation logic
  against all 19 real `knowledge/characters/*/entity.yaml` files, with
  a simulated Continue Writing hero (`NUM-CHR-000001`), produced a
  Featured Hero pick (`NUM-CHR-000006`, Lady Limit) that is
  confirmed different from the Continue Writing hero -- the exact
  repetition reported in item 2 no longer reproduces. The same script's
  reimplementation of `buildStorySetupSummary()` produced
  `"Ages 8-10 · Adventure · Curiosity, Courage"` for a fully-chosen
  Story Setup and `None` (rendered as no summary suffix) for an
  unchosen one, matching the PRD's own worked example and the
  no-fabricated-default requirement.

## v4.15.0 -- Guided Story Journey

### Request

A 15-task PRD asking Story Architect to become "a creative editor that
guides the author from Scene 1 to a finished book," with the guiding
principle "an author should never wonder what comes next." Today,
approving a scene leaves the author on the same screen with no
guidance toward the next creative step, even though the next scene
already exists in the Blueprint.

### Design decisions

- **Tasks 4 (Story Journey Timeline) + 10 (Scene Progress) + 15
  (Persistent Creative Momentum) consolidated into one
  `StoryJourneyTimeline` component.** All three describe the same real
  per-scene lifecycle signal (`stageByIndex`, already computed by the
  Workspace) at different sizes: a `"compact"` chip row with an "X of
  Y scenes complete" caption, and a `"chain"` vertical connector list
  with per-step titles. A separate always-on "Continue Writing" card
  for Task 15 was judged redundant with the timeline's own glowing
  "current" state and was not built separately.
- **Task 2's "AI Editor Transition" summary is a rule-based template
  (`buildSceneCompletionSummary()`), not a live AI call.** This
  guarantees "a real completion summary grounded in the manuscript and
  blueprint... no fabricated observations" deterministically, whether
  or not the optional AI backend is configured -- the same discipline
  `storyArchitectProfile.ts`'s `computeCoPilotNotes()`/
  `computeDirectorSuggestions()` already hold themselves to.
- **Task 9's "AI Conversation Before Writing" is the one genuinely
  AI-backed piece** (`StoryEditorChat.tsx`), reusing
  `generateAiDraft()`/`getAiStatus()` exactly as `StoryCoPilot.tsx`
  does. Strictly advisory per the PRD: the response's `rationale` is
  shown as the editor's answer in a running Q&A history; there is no
  "apply" action, since a spoken answer to "should the river feel
  dangerous?" isn't a text edit to accept or reject.
- **Task 7's Continuity Checklist is built only from concrete
  structural signals this Canon actually has** -- a recurring
  Location, a recurring supporting Character, an emotion transition
  between two real scenes, and the Book's own audience band. No
  literary-motif detection ("the golden arrow returns") is attempted,
  since that would require inventing meaning the Blueprint doesn't
  encode.
- **Task 11's Book Progress omits the PRD mockup's fabricated
  word-count target** ("420 / 3,000") -- no such target exists
  anywhere in the real Blueprint schema -- and **relabels "Learning
  Goals Covered" as "Scenes with a Learning Purpose."** Scenes don't
  carry distinct `LearningObjective` entities of their own in this
  Canon, only the Book-level `learningGoal` plus each Scene's own
  `educational_purpose` text; the relabel names the real, honest proxy
  this app actually has instead of implying a metric that doesn't
  exist.
- **Task 12/13's Celebration + Production Pipeline reuse existing real
  actions.** "Read Book" reuses the already-built `StoryPreview`
  overlay as-is; "Publish to Canon" reuses the already-built
  `handleApprove()` / "Approve Blueprint & Create Story" action as-is
  -- `BookCompletionCelebration` doesn't duplicate either, it gives
  them a celebratory home. The other four production stages
  (Illustrations, Voice, Animation, Lesson) are shown as an
  **informational, non-clickable roadmap**: no real Scene/Book Canon
  entities exist for those Studios to operate on until *after*
  publish, and linking to them pre-publish would either 404 or require
  fabricating ids that don't exist yet.
- **"Assessment," present in the PRD's own mockup, is declined
  outright.** No real entity type or Studio exists anywhere in this
  app for an Assessment stage, unlike Illustrations/Voice/Animation/
  Lesson/Publication, which all have real, working Studios already.
- **Task 14's Cinematic Transitions scoped to tasteful CSS fade/
  slide-in animations**, all respecting `prefers-reduced-motion`,
  rather than literal page-turn/notebook-closing skeuomorphism or
  audio cues -- unfounded scope creep beyond what the guided-journey
  goal actually requires, and this app already has a dedicated
  post-publish cinematic system (`architectCinematic` in
  `StoryStudio.tsx`) that this release does not duplicate.
- **`allScenesApproved` gates the entire canvas, not just the last
  scene.** When every scene in the Blueprint is Approved,
  `BookCompletionCelebration` replaces the Storyboard/Focus canvas
  entirely (in both `layoutMode`s) rather than being just another
  per-scene state -- matching the PRD's "completing the final scene
  transitions into production instead of ending the workflow."

### Fix

- `storyJourney.ts` (new) -- pure helpers, all grounded in real
  `StoryArchitectSceneDraft` fields or a scene's own real lifecycle
  stage: `buildSceneCompletionSummary()`, `buildNextScenePreview()`,
  `buildPreviousSceneRecap()`, `buildWritingMission()`,
  `buildContinuityChecklist()`, `computeSceneReadiness()`,
  `buildJourneySteps()`/`countApprovedScenes()`,
  `computeBookProgress()`, `qualityBandForHealthPercent()` (reuses
  `computeBlueprintHealth()`'s existing percent, not a second
  metric), and `PRODUCTION_ROADMAP_STAGES`.
- `StoryJourneyTimeline` (new) -- compact chip row / vertical chain
  connector, shared by both the Completion Panel and (implicitly, via
  the same `buildJourneySteps()` data) the rest of the journey UI.
- `SceneCompletionPanel` (new) -- replaces the old static "Approved --
  locked in" banner as the entire content of an Approved scene's
  canvas: achievements list, embedded compact timeline, and (when a
  next scene exists) its Goal/Emotion/Est. Length plus a "Continue
  Writing Scene N+1 ->" primary action and a small "Revise this scene"
  secondary link.
- `SceneOpeningBriefing` (new) -- a collapsible "Previously" / "Today's
  Mission" / "Carry Forward" / "Scene Ready" panel shown at the top of
  a scene's Write stage, before the manuscript textarea.
- `StoryEditorChat` (new) -- the advisory AI conversation panel,
  inserted directly beneath `SceneOpeningBriefing`.
- `BookProgressPanel` (new) -- a small always-visible 4-stat grid
  (unused by this release's wiring pass, kept alongside
  `BookCompletionCelebration` for the same real `BookProgress` shape).
- `BookCompletionCelebration` (new) -- the end-of-book screen: stats,
  Read Book / Publish to Canon actions, and the informational
  production roadmap.
- `StoryArchitectWorkspace.tsx` -- computes `castNameById` (from the
  existing `heroOptions`), `journeySteps`/`bookProgress`
  (`buildJourneySteps()`/`computeBookProgress()` over the existing
  `scenes`/`stageByIndex`), `continuityQuality`
  (`qualityBandForHealthPercent(blueprintProgress.percent)`),
  `allScenesApproved`, and `previousSceneApproved`; gates the canvas
  with `allScenesApproved` in front of both the Focus and Storyboard
  branches; adds `handleAdvanceToNextScene()` (advances `activeIndex`
  and moves an unstarted next scene from Blueprint into Write, exactly
  `handleApprove`'s existing `Start Writing ->` transition); threads
  the new props into both existing `<SceneCard>` invocations.
- `SceneCard.tsx` -- the `stage === "approved"` block now renders
  `<SceneCompletionPanel>` instead of the old static banner; the
  `stage === "write"` block now renders `<SceneOpeningBriefing>` and
  `<StoryEditorChat>` immediately above the manuscript textarea.

### Declined, with reasons

- **A separate always-on "Continue Writing" card** (Task 15) -- the
  `StoryJourneyTimeline`'s own "current" glow already carries this
  signal; a second component would duplicate the same real data.
- **A live-AI "AI Editor Transition" summary** (Task 2) -- deliberately
  rule-based so it's always available and never risks an LLM inventing
  an observation the manuscript doesn't support.
- **A fabricated word-count target for Book Progress** (Task 11) --
  no such target exists in the real Blueprint schema; showing one
  would violate this session's "no fabricated data" convention.
- **"Assessment" as a production-roadmap stage** (Task 12/13) -- no
  real entity type or Studio exists for it anywhere in this app.
- **Cross-session draft persistence** -- no backend persistence infra
  exists for in-progress Blueprint drafts, and v4.14.0 deliberately
  made re-opening Story Architect start fresh; out of scope here.
- **Literal page-turn/notebook-closing skeuomorphism and audio cues**
  (Task 14) -- scoped down to CSS fade/slide-in transitions that
  respect `prefers-reduced-motion`; this app already has a dedicated
  post-publish cinematic system (`architectCinematic`) this release
  does not duplicate.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean, zero errors.
- `npx tsc -b --force` -- clean, zero errors (the PRD's own explicit
  acceptance criterion).
- CSS brace-balance check across all 6 new `.css` files -- every file
  balanced (20/20, 21/21, 20/20, 8/8, 6/6, 19/19).
- className cross-reference between each new `.tsx`/`.css` pair -- no
  real gaps; the only apparent misses were template-literal state
  suffixes (`story-journey-dot-${step.state}`,
  `story-journey-chain-node-${step.state}`) that do exist as literal
  CSS classes once expanded.
- Real-data-derived logic check: a standalone Python reimplementation
  of `buildContinuityChecklist()`, `computeSceneReadiness()`,
  `buildNextScenePreview()`, `buildPreviousSceneRecap()`, and
  `computeBookProgress()` against three scene drafts built from real
  Detective Derivative Canon content (`NUM-SCN-000001`
  "Derivative Meets Delta," `NUM-SCN-000002`, `NUM-SCN-000003`)
  confirmed: the continuity checklist correctly detects the recurring
  location and cast member and the Curious -> Wonder emotion
  transition between scenes 1 and 2, and correctly resets when scene 3
  changes location and cast; Scene Readiness correctly gates on the
  missing learning goal and un-approved previous scene for scene 3;
  and Book Progress correctly reports 1 scene approved, 31 words
  written, a 1-minute reading estimate, and 2 of 3 scenes with a
  learning purpose.

## v4.16.0 -- AI Story Review & Refinement Studio

### Request

"I actually think this is the next major leap for Numeria." The
author's complaint: after "Approve Blueprint & Create Story," the
author is dropped straight into another authoring screen without ever
seeing what the AI actually produced -- "it feels like the AI
disappears." The requested fix reframes the flow as `Idea -> AI
Blueprint -> AI writes First Draft -> Author reviews entire story ->
Refine with AI -> Approve Story -> Begin Scene Writing`: a new
"Story Review Studio" full-manuscript read-through with a Story Score,
an AI Review Panel ("not fake -- grounded in deterministic review plus
AI commentary"), inline AI comments, highlight-to-rewrite editing with
a Before/After diff, an always-visible Story Consistency checklist,
and a "Story Evolution" draft-version history -- all before the author
enters scene-by-scene writing.

### Reconciling the PRD with what this app already ships

The attached `frontend.pdf` (a screenshot of the *current* Story
Vision entry screen followed by a raw, unstyled AI-generated
manuscript dump) captures the "before" state honestly, but the PRD's
imagined "before" flow (`Idea -> Blueprint -> Scene cards -> Start
writing`) undersells this app's real state: v4.11.0 and v4.15.0
already built a full per-scene Write/Review/Approved lifecycle (the
"Guided Story Journey") with real manuscript authoring, coaching
notes, and an end-of-book celebration -- none of that was the actual
gap. The real, narrower gap is exactly what the PRD's own complaint
describes: there was no way to have the AI draft a *whole* manuscript
in one pass and read it end-to-end, formatted, before diving into
scene-by-scene writing. Story Review Studio fills that one gap as a
new, optional stage inserted between Blueprint (scene planning) and
the existing Write stage -- it does not replace or duplicate the
Guided Story Journey, it feeds it a running start.

### Design decisions

- **"AI writes First Draft" reuses the existing `/api/ai/draft`
  contract for `entity_type: "Scene"` verbatim -- no backend changes.**
  Research read `ai_assist_service.py`'s `draft_scene` tool schema in
  full: it returns `name`/`summary`/`book`/`participants`/`concepts`/
  `rationale`, where `summary` (up to 2000 chars) is already the exact
  field `writeCoPilot.ts`'s "Continue Writing"/"Make More Cinematic"/
  etc. actions read as manuscript prose (see `WriteCoPilotMenu.tsx`,
  shipped in v4.11.2). This confirms the backend's Scene-draft
  machinery is already dual-purpose -- blueprint metadata *and* prose
  generation/rewriting -- so "AI writes First Draft" and "Highlight ->
  Rewrite" both reuse `generateAiDraft({entity_type: "Scene", ...})`
  and read `result.draft.summary`, exactly like the existing Write
  Co-Pilot.
- **Story Review Studio is opt-in, not a forced gate.** An author who
  writes scenes manually via the existing Storyboard -> Write flow
  never needs to visit it -- there's no AI-authored content to review
  in that path, and forcing a review screen on an author's own typed
  prose would be nonsensical. The Storyboard's action row shows
  "✨ AI Writes First Draft" when no scene has any manuscript text yet,
  or "📖 Review Full Story" once at least one scene does (AI-drafted or
  human-written) -- either way it never overwrites text an author
  already wrote; scenes still missing a `draft` get an "AI Writes the
  Rest" action inside Review Studio itself.
- **"Approve Story" (inside Review Studio) is deliberately NOT the
  real Canon publish gate.** `handleApprove()` -- validate, publish,
  `onPublished()` -- is completely unchanged and still the only thing
  that ever writes to Canon, at the bottom of the Storyboard, same as
  every prior release. Review Studio's own "Approve Story -> Lock
  Draft -> Begin Guided Scene Journey" button only moves scenes with
  written prose out of Blueprint into Write (the identical transition
  `handleAdvanceToNextScene()` already performs one scene at a time),
  pre-loaded with whatever draft text now exists, then returns to the
  Storyboard so the existing v4.11.0/v4.15.0 Guided Story Journey takes
  over. This satisfies the PRD's own "Only after approval does Scene
  Journey begin" without touching the Canon-write path at all.
- **The AI Review Panel is entirely deterministic, computed from the
  Blueprint's own real fields (`storyReview.ts`'s `computeStoryReviewScores()`),
  never an AI-fabricated percentage.** Educational Quality (does each
  scene's `educational_purpose` and prose share real words with the
  book's `learningGoal`?), Character Consistency (does the Hero appear
  in each scene, by participant list or by name in the prose?),
  Emotional Arc Coverage (does each scene have a stated `emotion`?),
  and Vocabulary/Age Fit (Flesch-Kincaid grade level, the same formula
  `computeSceneReviewNotes()` already uses for Review-stage coaching,
  compared against the target age band) are all real, inspectable
  numbers with a one-line "why" attached.
- **"Math Accuracy: 100%" declined and replaced with "Concept
  Grounding."** There is no honest, deterministic way to verify a
  prose scene's mathematical *correctness* from text alone -- this
  ships as whether the book's real mathematical concept name actually
  appears in each scene's prose, explicitly labeled "not a
  math-correctness check" in its own detail line, rather than
  fabricating an accuracy claim this app cannot back up.
- **"Story Consistency" (Character/Canon/Concept/Learning Goal/
  Continuity) is a new book-wide rollup** (`buildBookConsistencyChecklist()`),
  distinct from `storyJourney.ts`'s existing `buildContinuityChecklist()`
  (scoped to one scene's transition from its immediate predecessor).
  "Canon" checks real structural completeness (every scene has a title
  and summary); "Continuity" checks for back-to-back scenes both
  missing an emotional beat -- both real, checkable signals, not
  literary-motif detection.
- **"The AI reads its own work" (Editor's Note) is a real, on-demand
  `generateAiDraft()` call per chapter, not automatic.** A "💡 Ask the
  Editor about this chapter" button under each chapter fires one real
  advisory call (mirroring `StoryEditorChat.tsx`'s honesty discipline:
  the response's `rationale` is the comment, nothing is ever silently
  applied). Firing this automatically for every scene on open was
  declined -- unbounded AI cost the author never asked for, and it
  would compete with the manuscript for the reader's first impression,
  against the PRD's own "the story is the hero" principle.
- **Inline AI Comments scoped from "any paragraph" to "per chapter."**
  The existing backend tool schema returns one `rationale` string per
  call and has no mechanism to anchor structured comments to arbitrary
  paragraphs; building true per-paragraph AI commentary would require
  a new backend response schema (out of scope for this release). The
  Editor's Note above is the honest, shippable substitute -- genuinely
  AI-backed, just coarser-grained.
- **"Highlight Anything" ships as a real selection-to-rewrite menu**
  (mouse-up selection detection inside the manuscript, anchored to the
  scene it falls within via `data-scene-index`), offering Rewrite /
  Simplify / More funny / More emotional / More cinematic / More
  mystery / Shorter / Longer / Different ending -- each a real
  `generateAiDraft()` call scoped to just the highlighted excerpt
  (`buildSelectionRewriteBrief()`), with the full scene passed as
  context so the rewrite fits without repeating text outside the
  selection.
- **Rewrite Scope narrowed to "this selection" only** (no separate
  sentence/paragraph/chapter/story-wide scope picker). "Entire scene"
  is already covered by the existing per-scene Write Co-Pilot
  (`WriteCoPilotMenu.tsx`, v4.11.2); a story-wide rewrite scope was
  declined -- it would require chaining N AI calls and presenting N
  diffs at once, conflicting with the PRD's own "Like Git. Nothing
  lost" requirement without materially more UI than this release's
  scope allows.
- **Story Diff ships as a real Before/After confirm dialog** (reusing
  the shared `Dialog` component) shown before any rewrite is applied --
  the author must explicitly "Accept Rewrite" or "Discard," matching
  `WriteCoPilotMenu.tsx`'s existing preview-then-accept pattern exactly.
  A running "Revisions this session" log lists every accepted rewrite
  in the sidebar.
- **"Story Evolution" (Draft 1/2/3/Final) scoped to in-memory,
  session-local state.** No backend persistence exists for Story
  Architect drafts (consistent with v4.14.0's precedent that
  re-opening the Architect starts fresh) -- `draftVersionLabel()`
  only means something within one open workspace session, incrementing
  each time "Approve Story" is clicked. Cross-session persisted
  version history is declined for this release.
- **"Future Expansion" (other domains -- compliance training, medical
  education, university courses, etc.) treated as pure, non-binding
  vision, per the PRD's own framing.** Not a build requirement.

### Declined, with reasons

- Fabricated AI Review Panel percentages ("92%", "95%", "Ending: needs
  stronger payoff" as a literal claim) -- every score here is real and
  inspectable; qualitative notes only ever come from a real
  `generateAiDraft()` call, never invented.
- "Math Accuracy: 100%" -- no honest deterministic way to verify
  mathematical correctness from prose text; replaced with "Concept
  Grounding" (concept presence, explicitly not a correctness check).
- True per-paragraph, hover-to-reveal inline AI comments -- the
  backend's Scene-draft tool schema has no structured, paragraph-
  anchored response shape; would require new backend work. Shipped as
  a per-chapter, on-demand "Ask the Editor" note instead.
- Story-wide ("entire story") rewrite scope -- would require chaining
  N AI calls and reconciling N diffs against "nothing lost"; declined
  in favor of "this selection" (new) and "entire scene" (already
  covered by the existing Write Co-Pilot).
- Cross-session persisted "Story Evolution" version history -- no
  backend persistence infrastructure exists for Story Architect
  drafts; scoped to in-memory, session-local draft numbering.
- Forcing Story Review Studio on every author -- an author writing
  scenes manually never has AI-authored content to review, so the
  Storyboard offers it as an optional, clearly-labeled action rather
  than a mandatory gate.

### Implementation

- `storyReview.ts` (new) -- pure helpers: `buildManuscript()`
  (title-page + chapter assembly, falling back to `summary` when
  `draft` is empty), `computeStoryReviewScores()` (the deterministic
  AI Review Panel), `buildBookConsistencyChecklist()` (book-wide Story
  Consistency), `buildFirstDraftBrief()`/`buildEditorNoteBrief()`/
  `buildSelectionRewriteBrief()` (real `generateAiDraft()` brief
  builders, mirroring `writeCoPilot.ts`'s brief/component split), and
  `RewriteDiffEntry`/`draftVersionLabel()` for the session-local Story
  Diff/Evolution log.
- `components/StoryReviewStudio/StoryReviewStudio.tsx` (new) -- the
  full-screen manuscript read-through: title page, per-chapter prose
  with an on-demand Editor's Note, a scene-number filmstrip for
  navigation, a right sidebar (Story Score/Age/Hero/Concept/Goal, the
  AI Review Panel, the Story Consistency checklist, a revisions log,
  and the Approve Story action), a selection-to-rewrite floating menu,
  and a Before/After `Dialog` for confirming each rewrite.
- `StoryArchitectWorkspace.tsx` -- adds `"review-studio"` to the
  `Stage` type, a session-local `reviewDraftVersion` counter,
  `handleOpenReviewStudio()`, `handleUpdateSceneDraft()`, and
  `handleApproveReview()` (bumps every scene with written prose from
  Blueprint to Write, then returns to the Storyboard); the Storyboard
  Card's action row gains the dynamic "AI Writes First Draft" /
  "Review Full Story" button.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean (fixed three
  unused-variable errors caught on the first pass: an unused
  `estimateReadingMinutes` import, an unused `chapter` destructure in
  `buildBookConsistencyChecklist`, and an unused `context` parameter
  in `buildEditorNoteBrief`, which now genuinely uses
  `context.targetAgeLabel`).
- `npx tsc -b --force` -- clean, per this project's own acceptance
  criterion for cross-package type safety.
- CSS brace-balance check on `StoryReviewStudio.css` -- 58 open / 58
  close.
- className cross-reference between `StoryReviewStudio.tsx` and
  `StoryReviewStudio.css` -- no gaps; every `story-review-*` class
  referenced in the component is defined in the stylesheet.

## v4.16.1 -- Review Before Building (bugfix)

### Request

User report, verbatim: "it still goes to next page right after I put
somthing in the summary and AI generated the complete story - I don't
even have a chance to review it or change and update if needed."

### Root cause

`handleGenerate()` (the "Ground & Propose Blueprint" handler) called
`generateStoryBlueprint()`, then committed every field of the response
straight into live state (`setTitle`, `setSummary`, `setScenes`, ...)
and called `setStage("blueprint")` in the same function, before the
next render. There was no intervening moment where the author could
actually look at what the AI proposed -- the brief form and the fully
populated Storyboard were, from the user's perspective, the same
screen transition with nothing in between.

This is a different, earlier gap than the one v4.16.0 (Story Review
Studio) closed. v4.16.0 added a review stop for the *manuscript*
(after scenes have prose); this fixes the *blueprint proposal* itself
(title/summary/scene list), which had no review stop at all -- it was
applied unconditionally the instant the AI responded.

### Fix

`handleGenerate()` no longer commits its result. The response is
parked in a new `blueprintProposal` state while `stage` stays
`"vision"`. A new proposal card renders in its place: hero/concept/age
badges, title, summary, learning goal, rationale, and the full
numbered scene list (title + synopsis) exactly as the AI proposed it
-- still nothing written to any of the workspace's real state. Three
actions:

- **"Looks Good -- Open in Storyboard"** (`handleAcceptBlueprintProposal()`)
  -- runs the exact commit body `handleGenerate()` used to run
  unconditionally, then moves to `"blueprint"`. This is the only path
  that ever touches live state now.
- **"Regenerate"** -- calls `handleGenerate()` again with the same
  brief; the previous proposal stays visible (disabled buttons) while
  the new one loads, rather than flashing back to a blank form.
- **"Try a Different Idea"** (`handleDiscardBlueprintProposal()`) --
  discards the proposal and returns to the editable brief form. The
  brief text itself is left untouched so the author can tweak it
  instead of retyping.

Once inside the Storyboard, nothing else changes -- every field was
already editable there (title, summary, learning goal, age range, and
every scene via `SceneCard`), which was true before this fix and
remains true after it. The gap being closed here is specifically the
*moment before* that screen, not its editability.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean.
- `npx tsc -b --force` -- clean.
- CSS brace-balance check on `StoryArchitectWorkspace.css` -- 34 open
  / 34 close.
- className cross-reference for the new `story-architect-proposal-*`
  classes between `.tsx` and `.css` -- no gaps in either direction.

## v4.17.0 -- Audience & Refinement Controls

### Request

User PRD, verbatim (attached a manuscript excerpt as `frontend.pdf`):

> "Yes--absolutely. Age group and refinement should be first-class
> controls on this screen. The attached manuscript is long, heavily
> line-broken, and stylistically closer to an early-reader picture
> book, while the workflow may also target older readers. Without a
> visible audience control, the author cannot easily tell whether the
> language, pacing, vocabulary, and mathematical depth match the
> intended reader.
>
> The review screen should show a compact control bar above the
> manuscript: Audience / Reading level / Tone / Math depth, plus
> [ Refine for Audience ] and [ More Refinement Options ] buttons. The
> Refine menu should include 12 actions (Simplify for younger readers,
> Make suitable for middle/high school, Increase mathematical depth,
> Make more cinematic, Add emotion, Improve pacing, Strengthen
> dialogue, Shorten, Expand, Improve ending, Check Canon and
> mathematical accuracy). The system should always preview changes
> first: Current Version | Refined Version, then offer Apply / Edit
> First / Keep Current / Undo, and explain the impact (Changed /
> Preserved). The important rule: changing the age group must not
> silently rewrite the story -- it must generate a reviewable
> alternative while preserving the author's plot, characters, and
> intent."

### Design decisions

**Every control-bar readout is real and deterministic, not AI-guessed
or hardcoded to the mockup's literal example values.** This app's
long-standing convention (every v4.x Co-Pilot, v4.16.0's AI Review
Panel) is that anything presented as a fact about the manuscript must
be computed from real data, never fabricated to match a mockup:

- **Audience** -- the book's own real `targetAgeMin`/`targetAgeMax`
  (already a prop; no new field).
- **Reading level** -- the exact same Flesch-Kincaid grade the
  Vocabulary/Age Fit metric already computes
  (`computeAverageReadingGrade()`, pulled out of
  `computeStoryReviewScores()` so both consumers share one number),
  bucketed into friendlier labels (`readingLevelBand()`: Early
  Reader/Middle Grade/Middle School/Young Adult/Advanced) rather than
  reusing `gradeLevelLabel()`'s "Grade N" wording verbatim.
- **Tone** -- `toneFromEmotions()`, a fixed keyword-bucket heuristic
  over every scene's own real, author-typed `emotion` field (per
  `StoryArcRibbon`'s own doc comment, this field has "no governed
  vocabulary to map onto... precisely" -- a keyword bucket is the
  honest approach, not a fabricated governed vocabulary).
- **Math depth** -- `mathDepthForDomain()`, a fixed tier table over
  the book's primary concept's own real Canon `mathematicalDomain`
  field (Concepts are modeled as `Character` entities carrying
  concept-specific fields -- confirmed against
  `knowledge/concepts/NUM-CON-000001-detective-derivative/entity.yaml`).
  Resolved once in `StoryArchitectWorkspace.tsx` from the existing
  `entitiesById` map and passed down as `conceptMathematicalDomain`.

**Refinement never silently rewrites.** Every one of the 12 Refine
actions (`STORY_REFINEMENT_ACTIONS`) runs through
`buildWholeSceneRefinementBrief()`, which explicitly instructs the AI
to keep the same plot, characters, and intent, and to preserve a
concrete list of named terms (see below) -- then the result always
lands in a review-only proposal (`refinementProposal` state) that the
author must explicitly **Apply**. Nothing is ever written to a scene's
`draft` except through that one commit path, mirroring v4.16.1's
"buffered proposal before commit" pattern.

**Sequential, one-chapter-at-a-time refinement queue.** No
batch/multi-scene `generateAiDraft()` call exists in this app (v4.16.0
Declined already ruled out true simultaneous multi-chapter rewriting).
Picking a Refine action starts a `RefinementQueueState` over every
chapter with real written prose (`scenesWithDraft()` -- chapters that
are still bare structural synopses are skipped, since refining a
synopsis the author never actually wrote as prose isn't a genuine
"revision"). The Dialog title reads "chapter X of N"; **Apply** commits
and advances, **Keep Current** skips and advances, **Stop Refining**
exits the queue early.

**"Edit First" is a toggle, not a separate flow.** The After panel
starts as read-only rendered text; clicking **Edit First** swaps it for
a `<textarea>` seeded with the AI's proposed text, and **Apply** then
commits whichever text is currently in that panel (edited or not).

**Undo lives in the existing sidebar revision log, not as a fourth
queue button.** Every accepted refinement (from the queue or the
original highlight-to-rewrite popup) already lands in `acceptedDiffs`
with its own real `before` text. `undoAcceptedDiff()` reverts a scene
to that stored `before` text and removes the entry -- no new undo
stack needed, and this also means Undo now works for v4.16.0's
existing selection-rewrites, not just the new whole-chapter ones.

**"Explain the impact" is real stats + the AI's own real rationale,
never fabricated categorized bullets.** The PRD's mockup shows a
literal example ("Changed: shorter sentences, clearer vocabulary...
Preserved: Vector, silver bird, golden arrow..."). Inventing
categorized "Changed:" claims the AI never actually made would be
fabricated UI copy. Instead:

- **Changed** is shown as real, computed deltas: word count
  before/after and reading-level band before/after
  (`computeRefinementImpact()`), plus the AI's own genuine `rationale`
  field (the same mechanism v4.16.0's Editor's Note already
  established as real, requested commentary) shown as a labeled
  editorial note -- never invented "changed" bullet categories.
- **Preserved** is a real, deterministic containment check:
  `extractPreservedTerms()` pulls capitalized-word runs (a plain
  proper-noun heuristic, not an NLP model) out of the *original*
  chapter text, plus the hero and concept names unconditionally, then
  `checkPreservedTerms()` verifies each term's presence in the
  *refined* text via case-insensitive string containment after the
  rewrite comes back. A term that didn't survive is flagged with a
  warning icon rather than silently dropped from the list -- an honest
  negative result, not hidden.

**"Check Canon and mathematical accuracy" stays advisory-only.**
Reuses the exact Editor's-Note pattern v4.16.0 already established
(`buildCanonAccuracyCheckBrief()`, mirroring `buildEditorNoteBrief()`):
one real AI finding per chapter with prose, shown in a read-only
report Dialog with an explicit "advisory only, not a certified
accuracy verification" description. Per v4.16.0's own Declined
section, there is no honest deterministic way to verify a prose
scene's mathematical *correctness* from text alone -- this was already
decided and is simply extended to the new whole-story surface rather
than re-litigated or quietly downgraded into a fabricated pass/fail.

### Declined, with reasons

- **College / corporate-training audience tiers** -- the PRD's closing
  line mentions "ages 5-7, 8-10, middle school, high school, college,
  or even corporate training" as future editions. Only the three tiers
  the PRD's own Refine menu actually lists (younger/middle
  school/high school) are implemented as one-click presets; college
  and corporate training have no defined vocabulary, tone, or math
  depth target anywhere in this app's data model, so building presets
  for them now would mean inventing requirements never specified.
  "More Refinement Options" already covers ad hoc adjustment via the
  other 9 actions.
- **Simultaneous multi-chapter refinement in one AI call** -- reaffirms
  v4.16.0's existing Declined precedent. The sequential one-at-a-time
  queue is the honest implementation given the real
  `generateAiDraft()` contract.
- **A governed "Changed:" bullet taxonomy** (e.g. always exactly
  "shorter sentences / clearer vocabulary / stronger dialogue")  --
  would require either a fabricated classifier or a hardcoded template
  that doesn't reflect what the AI actually did to a given chapter.
  Real word-count/reading-level deltas plus the AI's own rationale text
  is the honest substitute.
- **A green-checkmark "math verified" state for Canon check** -- stays
  advisory-only per the reasoning above; a checkmark would overstate
  what a language model reading prose can actually certify.
- **Age-group control also rewriting the Blueprint's stored
  `targetAgeMin`/`targetAgeMax`** -- Refine actions only ever produce
  reviewable manuscript-prose alternatives; they never touch the
  book's actual target-age fields. Changing the *book's* declared
  audience (as opposed to trying an audience-shifted rewrite) remains
  the existing age-range fields on the Blueprint stage, unchanged by
  this release.

### Implementation

- `storyReview.ts` -- `scenesWithDraft()`, `computeAverageReadingGrade()`
  (shared with `computeStoryReviewScores()`), `readingLevelBand()`,
  `toneFromEmotions()` + `TONE_KEYWORDS`, `mathDepthForDomain()` +
  `MATH_DEPTH_TIER`, 8 new `ReviewRewriteAction` values,
  `STORY_REFINEMENT_ACTIONS` (12-item menu) and
  `AUDIENCE_REFINEMENT_ACTIONS` (3-item quick-action subset),
  `buildWholeSceneRefinementBrief()`, `buildCanonAccuracyCheckBrief()`,
  `extractPreservedTerms()` / `checkPreservedTerms()` /
  `computeRefinementImpact()`.
- `StoryReviewStudio.tsx` -- control bar (4 readouts + 2 buttons + 2
  popovers), sequential refinement queue Dialog (Before/After compare,
  impact stats, preserved-terms checklist, AI rationale, Apply/Edit
  First/Keep Current/Stop Refining), Canon-check advisory report
  Dialog, per-entry Undo button in the "Revisions this session" list
  (now also covers v4.16.0's existing selection rewrites).
- `StoryReviewStudio.css` -- `.story-review-control-*`,
  `.story-review-refinement-*`, `.story-review-canon-check-*`,
  `.story-review-revision-log-item`/`-undo`.
- `StoryArchitectWorkspace.tsx` -- resolves `conceptMathematicalDomain`
  from the existing `entitiesById` map and passes it into
  `StoryReviewStudio`.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean.
- `npx tsc -b --force` -- clean.
- CSS brace-balance check on `StoryReviewStudio.css` -- 82 open / 82
  close.
- className cross-reference between `StoryReviewStudio.tsx` and
  `StoryReviewStudio.css` -- no gaps (one apparent miss,
  `story-review-chapter-`, is the `id={...}` scroll-anchor template
  literal, not a className).

## v4.18.0 -- Direct to Draft (AI Creative Partner flow-reorder)

### Request

User PRD, verbatim (the user's own version label, "v4.16.0", collided
with an already-shipped release; this app's next version is v4.18.0):

> "I think you've reached the point where the platform needs to evolve
> from an AI Story Architect into an AI Creative Partner.
> Looking at the current UI, there are still too many manual fields
> before you ever get to the exciting part -- the story. The Storyboard
> is essentially asking you to become a project manager instead of a
> storyteller. The screenshots show that after generating the
> blueprint, you're still manually filling Narrative Purpose,
> Educational Purpose, Characters, Location, Summary, etc., before
> experiencing the story.
> I'd redesign the flow completely.
> New Flow: Idea -> AI Blueprint -> AI Writes Entire First Draft ->
> Story Review Studio -> Author edits -> AI refines -> Approve Story ->
> Scene Writing (optional) -> Publish.
> Story Review Studio [should show]: book-like header, then the Entire
> Story manuscript -- exactly like reading a book. AI Review Panel
> (Story Coach), Reader Controls (Age / Style / Tone / Educational
> Depth -- one click, entire manuscript regenerates), AI Refine menu,
> Compare Versions, Accept (Keep Current / Apply Changes / Merge /
> Undo). Scene Breakdown only after the author approves the entire
> story. Director Timeline at the bottom with qualitative per-scene
> tags. A persistent 'AI Director' panel. Reading Experience should
> look like Apple Books / Kindle -- large typography, lots of
> whitespace, minimal controls, the manuscript is the hero.
> Golden Rule: the Story Architect should optimize for creative flow,
> not data entry. The author should spend their time reading, refining,
> directing, improving -- not filling out forms."

### Design decisions

**The PRD's own imagined flow already exists in this app -- almost.**
Research into the real two-axis state machine
(`Stage = "vision" | "blueprint" | "review-studio" | "publishing"`,
orthogonal to each scene's own
`SceneLifecycleStage = "blueprint" | "write" | "review" | "approved"`)
found that Story Review Studio (v4.16.0), its AI Review Panel/Story
Coach (v4.16.0), Reader Controls for Audience/Reading level/Tone/Math
depth (v4.17.0), the 12-action AI Refine menu with Compare/Apply/Keep
Current/Undo (v4.16.0/v4.17.0), and the optional per-scene Scene
Writing journey (v4.11.0/v4.15.0) are all already shipped and reused
unchanged here. The one real gap, and the one the author's own
complaint is actually about, is *sequencing*: accepting an AI
blueprint used to land the author on the Storyboard -- the screen with
the per-scene Narrative Purpose / Educational Purpose / Characters /
Location / Summary fields from the PRD's own screenshots -- as the
*mandatory first stop*, with Story Review Studio and the actual
first-draft-writing AI call both sitting one and two manual clicks
away, respectively.

**The fix is a pure flow-reorder, not a rebuild.** Accepting a
blueprint proposal (`handleAcceptBlueprintProposal()`) now jumps
straight to `Stage = "review-studio"` and sets a new one-shot
`autoDraftPending` flag instead of landing on the Storyboard. Review
Studio picks that flag up on mount and automatically calls its own
existing `handleDraftAll()` -- the exact same function the "AI Writes
the Rest" button already called, with the exact same AI-status check,
per-scene brief, and error handling. The result: an author who accepts
a blueprint sees their entire manuscript being written in front of
them, then the real manuscript itself -- never an empty form. The
Storyboard and its per-scene fields still exist, reachable via
"Close", and remain the on-ramp for the PRD's own "Scene Writing
(optional)" step and for manually-built blueprints (`+ Add Scene`,
with no AI proposal), which never set `autoDraftPending` and are
completely unaffected.

**One-shot, ref-guarded, so it can never re-fire.**
`onAutoDraftConsumed` clears `autoDraftPending` back to `false` the
instant the effect starts (not after the drafting finishes), so
closing and reopening Review Studio later, or React 18 Strict Mode's
development-only double-invocation of effects, can never trigger a
second overlapping `handleDraftAll()` run. A `useRef` boolean
(`autoDraftStartedRef`) provides the actual guard, following this same
codebase's established Strict-Mode-safe one-shot-effect pattern.

**The Storyboard's proposal-review button text now matches where it
actually goes.** "Looks Good -- Open in Storyboard" -> "Looks Good --
Write My Story", since the button no longer opens the Storyboard.

### Declined, with reasons

- **Reader Controls "Style" (Adventure/Mystery/Comedy/Fantasy/
  Detective/Sci-Fi/Historical/Corporate Training) as a new regeneration
  axis** -- v4.17.0 already shipped Audience/Reading level/Tone/Math
  depth as the deterministic, real-data-backed control-bar readouts
  for this screen. A "Story Style" genre axis has no Canon field or
  deterministic derivation anywhere in this app to back it (unlike
  Tone, which is a real keyword-bucket over the scene's own authored
  `emotion` text) -- shipping it would mean a purely decorative dropdown
  with no honest effect, which this app's every prior release has
  explicitly declined to do.
- **"Merge" as a fourth Accept action** -- v4.17.0's Accept flow is
  Apply / Edit First / Keep Current / Stop Refining (queue) plus a
  highlight-to-rewrite Accept/Undo (selection). A true content-level
  merge of two independent manuscript versions (as opposed to
  accepting or discarding one AI proposal wholesale) is a materially
  new capability with no existing infrastructure to reuse, and the
  PRD does not specify what a partial merge would actually preserve
  or combine -- building it now would mean inventing the semantics.
  "Edit First" already covers the common real case (take the AI's
  version, hand-adjust a few lines, apply).
- **Persistent proactive "AI Director" panel** ("Director says: Scene
  4 is the emotional turning point...") -- this app's established,
  repeatedly-reaffirmed convention (v4.16.0's Declined section, and
  every Co-Pilot release since v4.0.0) is that AI commentary is always
  author-requested (Editor's Note, Refine, Canon check), never
  proactively injected as unsolicited running commentary, because
  proactive suggestions with no deterministic trigger condition would
  either fire arbitrarily or require fabricating a "when is this
  worth mentioning" heuristic with no real basis. The existing
  on-demand Editor's Note per chapter already covers "what does the AI
  think of this scene" without the fabricated-urgency framing.
- **Director Timeline with qualitative per-scene tags** (Good / Needs
  Work / Excellent / Needs Dialogue / Too Long) -- would require an AI
  or heuristic to grade each scene into one of five subjective
  buckets with no defined rubric anywhere in this app; the real,
  already-shipped `StoryArcRibbon`/`EducationalJourney` per-scene
  indicators use deterministic signals (word count, presence of prose,
  emotion keyword) rather than invented qualitative grades.
  Deferred pending a real, defined grading rubric.
- **Full Apple Books/Kindle typographic overhaul** (large typography,
  maximal whitespace, "manuscript is the hero") -- v4.16.0's Story
  Review Studio is already a book-like, manuscript-first reading
  layout by design; a full visual redesign pass is a separate,
  substantial UI-polish release on its own (matching this app's
  precedent of shipping visual-refinement PRDs as their own dedicated
  releases, e.g. v1.15.0, v3.7.1, v4.10.1) rather than folded into a
  flow-sequencing fix.

### Implementation

- `StoryArchitectWorkspace.tsx` -- new `autoDraftPending` state (next
  to `reviewDraftVersion`); `handleAcceptBlueprintProposal()` now sets
  `Stage = "review-studio"` (bumping `reviewDraftVersion`) and
  `autoDraftPending = true` instead of `Stage = "blueprint"`; passes
  `autoDraftAll={autoDraftPending}` and
  `onAutoDraftConsumed={() => setAutoDraftPending(false)}` into
  `<StoryReviewStudio>`; proposal-review button relabeled "Looks Good
  -- Write My Story".
- `StoryReviewStudio.tsx` -- new optional `autoDraftAll` /
  `onAutoDraftConsumed` props; a `useRef`-guarded `useEffect` that
  calls the existing `handleDraftAll()` once when `autoDraftAll` is
  true, then immediately consumes the flag via
  `onAutoDraftConsumed?.()`. No new drafting logic -- the existing
  "AI Writes the Rest" banner (with its `draftingAll` "Writing..."
  state and `draftError` messaging) already surfaces progress for this
  auto-triggered run with no changes needed.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean.
- `npx tsc -b --force` -- clean.
- Confirmed `autoDraftPending` is set in exactly one place
  (`handleAcceptBlueprintProposal()`); the Storyboard's own manual
  "AI Writes First Draft"/"Review Full Story" button
  (`handleOpenReviewStudio()`) and manually-built blueprints (no AI
  proposal accepted) never touch it, so both remain unaffected.

## v4.18.1 -- Empty Blueprint Guard (bugfix)

### Request

The user reported, with a screenshot, that Story Review Studio opened
completely empty right after accepting an AI blueprint: "0 scenes",
"0 words", "~0 min read", "Not enough prose yet", and a red warning
that there was no manuscript text to refine. They diagnosed it as a
state-handoff bug -- the manuscript/scene drafts not being carried into
Review Studio alongside the book metadata -- and asked for a fix
ensuring the full generated story reaches Review Studio with no loss
of content.

### Root cause (confirmed against the real code, not the user's
### hypothesis)

This app already uses a single canonical scene representation
(`StoryArchitectSceneDraft[]`, each with its own `draft: string`
field) shared end-to-end between the Storyboard, Story Review Studio,
and the publish path -- there is no second, disconnected
"whole-manuscript string" anywhere to fall out of sync, so the
handoff architecture the user described does not apply to this
codebase.

The real bug: `generate_blueprint()`'s tool schema declares
`"scenes": {"minItems": 3, "maxItems": 10, ...}`, but Anthropic's
tool-use JSON Schema validation does not strictly enforce array-length
keywords like `minItems` -- only `type` and `required` are reliably
enforced. Nothing in the backend re-checked that the model actually
honored `minItems: 3`, and nothing in the frontend's Blueprint
Proposal review card (`blueprintProposal.scenes.map(...)`) blocked
acceptance of a blueprint with fewer scenes, down to zero. A
generation that returned `scenes: []` was accepted as a normal
success all the way through, and (as of v4.18.0's flow-reorder)
landed the author directly in Story Review Studio with `scenes = []`
-- `buildManuscript([])` returns zero chapters, `scenesNeedingFirstDraft([])`
returns nothing so the auto-draft banner never renders either, and
the reading-level/word-count/audience readouts all had nothing to
compute from. Every visual detail in the screenshot (0 scenes, 0
words, no draft banner, no error, populated Hero/Concept/Goal badges)
is consistent with `scenes.length === 0`, not a lost-manuscript
handoff.

### Fix

- **Backend** (`story_architect_service.py::generate_blueprint()`) --
  added a check right after the scenes list is built: `if
  len(scenes) < 3: raise RuntimeError(...)`, enforcing the tool
  schema's own declared minimum instead of just hoping the model
  honors it. This mirrors the two existing validation checks just
  above it (invalid Hero id / invalid Concept id) and surfaces through
  the same `/api/story-architect/blueprint` router's generic
  `except Exception` handler as a 502 with an honest message -- no new
  error-handling path was needed.
- **Frontend** (`StoryArchitectWorkspace.tsx`), defense in depth --
  the Blueprint Proposal review card now shows a `StatusMessage`
  warning and disables "Looks Good -- Write My Story" when
  `blueprintProposal.scenes.length === 0`; `handleAcceptBlueprintProposal()`
  itself also refuses to commit and navigate for a scene-less draft,
  regardless of how it's invoked. With the backend fix in place this
  should be unreachable via the normal AI path, but it means the one
  function that jumps straight into Story Review Studio (v4.18.0)
  never does so for an empty blueprint, full stop.

### Declined, with reasons

- **Rearchitecting scene/manuscript state into the user's proposed
  `StorySceneDraft`/manuscript-join model** -- this app already has
  exactly that architecture (`StoryArchitectSceneDraft[]` with a
  `draft` field, joined into a manuscript by `buildManuscript()`); it
  was not the source of the bug, so there was nothing to rebuild.
- **A generic "block navigation if no scene has draft text" guard on
  entering Review Studio** -- the user's own acceptance criteria
  effectively asked for this, but it would directly break v4.18.0's
  intended behavior: scenes legitimately have no draft text yet the
  moment Review Studio mounts and starts auto-writing them. The guard
  implemented instead targets the actual defect (`scenes.length ===
  0`, i.e. no scenes at all), not the normal empty-then-being-written
  transient state.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean.
- `npx tsc -b --force` -- clean.
- `python3 -c "import ast; ast.parse(...)"` on
  `story_architect_service.py` -- clean.
- Confirmed the new `RuntimeError` is caught by the same generic
  `except Exception` clause in `routers/story_architect.py` that
  already surfaces the Hero/Concept validation errors, so no router
  changes were needed.

## v4.18.2 -- Doubled Error Message (bugfix)

### Request

Live smoke test of v4.18.1's own fix (screenshot) showed the guard
working -- an honest error now appears instead of an empty Review
Studio -- but the message itself read: "Story Blueprint generation
failed: Story Blueprint generation failed: the model proposed too few
scenes (0, need at least 3). Try Regenerate, or rephrase your Story
Vision." -- doubled.

### Root cause

`routers/story_architect.py`'s generic `except Exception as exc:`
handler already prepends `f"Story Blueprint generation failed:
{exc}"` when converting any exception from `generate_blueprint()` into
an `HTTPException`. v4.18.1's new `RuntimeError` message included that
exact same prefix itself, so it appeared twice once the router added
its own copy. The two pre-existing validation errors right above it
(invalid Hero id / invalid Concept id) don't have this problem because
their message text never included the prefix in the first place.

### Fix

Removed the redundant prefix from the v4.18.1 `RuntimeError` message
in `story_architect_service.py` so it now reads simply "The model
proposed too few scenes (N, need at least 3). Try Regenerate, or
rephrase your Story Vision." -- matching the style of the two existing
validation errors, with the router adding its one prefix as before.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` -- clean (no frontend files
  touched, re-run for completeness).
- `python3 -c "import ast; ast.parse(...)"` on
  `story_architect_service.py` -- clean.

## v4.18.3 -- Long Story Vision Support (bugfix)

### Request

Even with v4.18.1's guard reporting honestly, the same Story Vision (a
complete ~4,700-character pasted manuscript, "Vector: Finding the Way
Home") failed with "the model proposed too few scenes (0)" on every
attempt -- deterministic failure, not model randomness.

### Root cause

`generate_blueprint()` called the API with `max_tokens=2200`. Given a
long full-manuscript vision, the model writes a long summary and
detailed per-scene outlines and hits that output limit mid-tool-call;
a response truncated by `max_tokens` returns a partial `tool_use`
input, typically with the (last, largest) `scenes` array missing
entirely. `draft.get("scenes", [])` then read as zero scenes -- every
time, for this vision. Nothing checked `response.stop_reason`, so the
truncation was invisible. Secondarily, the system prompt never told
the model what to do when the vision IS a finished story rather than
a short premise.

### Fix

- `max_tokens` raised 2200 -> 6000 for blueprint generation (the
  alignment call keeps 2200 -- its output is per-scene status labels
  plus optional revisions, a much smaller shape).
- Explicit `stop_reason == "max_tokens"` check that raises an honest
  "response was cut off (output limit reached)" error instead of the
  misleading zero-scenes message, in the unlikely case 6000 is ever
  hit.
- New system prompt rule 10: a Story Vision may be anything from a
  one-line idea to a complete manuscript; if it's a full/partial
  story, derive the blueprint FROM it (segment its actual events into
  3-10 ordered scenes, preserve title/characters/plot, infer learning
  goal and audience) rather than rejecting it or returning an empty
  scene list.
- Consistency: the pre-existing "did not return a structured
  blueprint" error also dropped its redundant "Story Blueprint
  generation failed:" prefix (the router adds that once -- same
  doubled-prefix class as v4.18.2).

### Verification

- `python3 -c "import ast; ast.parse(...)"` on
  `story_architect_service.py` -- clean.
- Confirmed only the blueprint call's `max_tokens` changed; the
  v4.13.0 alignment call is untouched.

## v4.19.0 -- Blueprint Generation Resilience

### Request

Follow-up to the v4.18.x empty-blueprint incident. The user asked for
five things: (1) validate at least 3 scenes, (2) automatically retry
malformed AI responses once with a repair prompt, (3) detect
full-manuscript input and offer "Break This Story into Scenes",
(4) detect hero mismatch (they had selected Tangent while the pasted
story was about Vector), (5) preserve the original text so nothing is
lost.

### Design decisions

- **(1) and (5) were already true.** The 3-scene minimum shipped in
  v4.18.1; the brief text has always been left untouched on failure
  (generation errors never clear the form).
- **(3) is now the default behavior, not a dialog.** v4.18.3's system
  prompt rule 10 instructs the model to segment a full/partial
  manuscript into ordered scenes -- so "Break This Story into Scenes"
  is simply what Ground & Propose Blueprint does with manuscript
  input. (And the deterministic 0-scene failure the user was actually
  hitting was v4.18.3's max_tokens truncation, not the model
  "treating" the manuscript as unbreakable.)
- **(2) Auto-retry: exactly once.** `generate_blueprint()` now checks
  the raw scene count immediately after the first model call; if
  under 3, it re-calls once with the original message plus an
  explicit corrective instruction (state the invalid count, restate
  the 3-10 requirement and per-scene fields, restate the
  segment-a-full-story rule). Only then does the v4.18.1 hard gate
  fire, with its message updated to say "even after an automatic
  retry". Exactly one retry -- unbounded loops against a paid model on
  a malformed-output path would be worse than an honest error. The
  call/truncation-check/tool-use-check logic was factored into a
  local `_call_model()` closure so the retry reuses it verbatim.
- **(4) Hero/Vision mismatch: deterministic, advisory, one-click
  fix.** A `useMemo` in the Vision form checks -- case-sensitive,
  word-boundary, so capitalized character names like "Vector" match
  but common lowercase words like "function"/"constant" in prose
  don't false-positive -- whether the selected Hero's name appears in
  the brief. If it doesn't, but another known Hero's name does, a
  warning names both and offers a "Use <name> instead" button that
  switches the dropdown. Never blocks generation: naming a different
  character than the story's protagonist is unusual but legitimate,
  so this stays advisory (consistent with this app's advisory-only
  convention for anything heuristic).
- Also fixed in passing: the API-error path's own message had the
  same doubled "Story Blueprint generation failed:" prefix class as
  v4.18.2 (service prefix + router prefix); the service-side prefix
  is now "The AI request failed:".

### Declined, with reasons

- **A three-option manuscript-detection dialog ("Break This Story
  into Scenes / Use as Story Vision / Shorten with AI")** -- the first
  two options now collapse into one (segmenting IS how a manuscript
  is used as a vision, per rule 10), and "Shorten with AI" is a new
  generation capability with its own review/consent questions, not a
  recovery mechanism for this bug. A modal fork before every long
  paste would add friction to a path that now just works.
- **More than one automatic retry** -- per the reasoning above.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` + `npx tsc -b --force` --
  clean.
- `python3 -c "import ast; ast.parse(...)"` on
  `story_architect_service.py` -- clean.
- Confirmed the retry consumes the raw pre-parse scene count (the
  later Canon-filtering of scene characters/locations never drops
  whole scenes, so raw and parsed counts agree).

## v4.20.0 -- Living Story Editor

### Request

User PRD (10 items), after confirming the v4.18.x/v4.19.0 pipeline now
works end-to-end: "The screen still feels like a document reviewer,
not a creative writing studio... make the story occupy almost the full
screen." Items: (1) manuscript as the hero (~70-80% of workspace),
(2) floating AI writing toolbar on selection, (3) AI margin
suggestions with Apply/Ignore, (4) Writing/Reading/Side-by-Side modes,
(5) descriptive scene navigation instead of numbered circles, (6)
educational insights that explain rather than score, (7) a Character
Coach card, (8) a Story Flow beat ribbon whose active beat glows while
reading, (9) one-click audience preview regenerating only a passage,
(10) cinematic polish (clean typography, whitespace, minimal chrome,
translucent toolbars).

### Design decisions

- **(4) Writing / Reading modes.** New `viewMode` toggle in the
  topbar. Writing keeps the working chrome; Reading strips the
  control bar, sidebar, draft banner, synopsis badges, editor-note
  triggers, and selection interactions -- leaving only the manuscript,
  full-width and centered at book-scale type (20px/1.9 serif). This
  is also what delivers (1): in Reading mode the manuscript IS the
  workspace, and in Writing mode the chrome around it got lighter.
- **(5) Story Journey nav.** The topbar's numbered filmstrip is
  replaced by a descriptive chapter list at the top of the sidebar:
  real chapter titles, a real has-prose ✓/○ mark, click to scroll,
  and the in-view chapter highlighted.
- **(8) Story Flow ribbon.** A slim ribbon under the topbar showing
  the arc the blueprint actually declares -- each scene's own real,
  authored `narrative_beat`, consecutive duplicates collapsed -- with
  the in-view chapter's beat softly glowing. No invented qualitative
  grades (that was already declined in v4.18.0's Director Timeline
  decision); this ribbon only surfaces real authored data.
- **In-view tracking is real.** One `IntersectionObserver` over the
  chapter sections drives both the Journey highlight and the ribbon
  glow.
- **(2) was already shipped** (v4.16.0's selection popup with 9
  rewrite actions, non-destructive Before/After review) and is
  untouched. **(3)'s core demand -- "the manuscript remains under
  author control" -- has been the architecture since v4.0.0/v4.16.0:
  nothing ever auto-replaces text.
- **(10) Cinematic polish, scoped.** Serif book typography for the
  manuscript (Georgia stack, 18px/1.8 writing, 20px/1.9 reading),
  generous chapter separation with hairline rules instead of boxes,
  translucent blurred topbar and ribbon, softened sidebar card
  borders, smooth scroll.

### Declined, with reasons

- **Proactive AI margin suggestions** ("Consider introducing the
  golden arrow earlier") -- reaffirms v4.18.0's AI-Director decline and
  the app-wide convention: AI commentary is author-requested (the
  per-chapter Editor's Note, Refine, Canon check), never unsolicited
  running commentary, because proactive suggestions need a fabricated
  "when is this worth saying" heuristic. The requested Apply/Ignore
  mechanics already exist on every requested rewrite.
- **Side-by-Side as a third view mode** -- the v4.17.0 refinement
  queue already shows Current vs Refined side-by-side for every
  proposal; a permanent third mode would duplicate it with nothing to
  compare against outside a refinement.
- **Character Coach card** ("Appears confident. Missing: Magnitude,
  Displacement...") -- "appears confident" is an unverifiable AI mood
  claim, and "missing vocabulary" requires a governed per-concept
  vocabulary list that does not exist in Canon. Shipping it would
  mean fabricating both. The sidebar's real Hero/Concept/Goal facts
  and deterministic consistency checklist remain.
- **Explanatory educational insights (6) as AI prose** -- the AI
  Review Panel's metrics each already carry a real `detail` sentence
  computed from the actual text; replacing percentages with generated
  natural-language claims about educational quality would trade
  honest arithmetic for fabricated pedagogy. Unchanged.
- **One-click audience preview regenerating a single passage (9)** --
  v4.17.0's audience actions already do reviewable audience-shifted
  rewrites chapter-by-chapter, and the selection popup already covers
  passage-scoped rewrites. A parallel per-passage audience preview
  would be a third copy of the same machinery.

### Implementation

- `StoryReviewStudio.tsx` -- `viewMode` state + topbar toggle;
  `activeChapterIndex` via `IntersectionObserver`; `beatFlow` memo
  from scenes' real `narrative_beat`s; Story Flow ribbon; Story
  Journey sidebar card (replaces numbered filmstrip); Reading-mode
  conditionals on control bar, sidebar, draft banner, badges,
  editor-note triggers, and the selection `onMouseUp`.
- `StoryReviewStudio.css` -- mode toggle, beat ribbon (+active glow),
  Story Journey list, serif manuscript typography, chapter hairline
  separation, translucent topbar/ribbon, reading-mode full-width
  rules.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` + `npx tsc -b --force` --
  clean.
- CSS brace balance -- 106 open / 106 close.
- className cross-reference TSX->CSS -- no gaps (the one apparent
  miss, `story-review-chapter-`, is the id scroll-anchor template
  literal, same as v4.17.0's check).

## v4.21.0 -- Concept Grounding Coach

### Request

After confirming the v4.18-v4.20 pipeline works end-to-end, the user
identified the Concept Grounding readout ("14% -- Subtraction shows up
in 1/7 scenes") as "one of the most valuable pieces of feedback on the
page" -- the AI has effectively discovered the educational objective is
drifting -- and asked that it become coaching rather than grading: a
drift warning naming the learning goal, per-scene suggestions for
where to weave the concept in, and an apply path. They also sketched
two further ideas: per-scene review blocks for every chapter, and a
click-any-paragraph Story Coach with missing-vocabulary lists.

### Design decisions

- **The coach is the metric made actionable, with the same honesty
  rules.** A new sidebar "⚠ Concept Grounding Coach" card appears only
  when at least one written chapter never mentions the concept by name
  (`chaptersMissingConcept()` -- word-boundary, case-insensitive, the
  same containment idea the metric's "1/7 scenes" detail already
  uses). It shows the book's real `learningGoal`, lists the exact
  chapters missing the concept (click scrolls to them), and carries an
  explicit caveat: "Name-mention check only -- not a measure of
  teaching quality."
- **"Apply Suggestions" = the existing reviewable queue, scoped.** One
  new whole-chapter refinement action, `concept_grounding` ("weave the
  concept into the events already in this chapter, let the hero use
  it, don't become a textbook"), launched by the coach's "✨ Ground
  <Concept> in N chapters" button over exactly the missing chapters.
  `startRefinement()` gained an optional `onlyIndices` parameter --
  everything else is the v4.17.0 queue verbatim: Before/After compare,
  real impact stats, preserved-terms checklist, AI rationale, and an
  explicit Apply per chapter. Nothing applies in bulk without review.
- **Per-chapter quick action.** Chapters missing the concept also get
  a "📚 Ground <Concept> here" button beside the existing Editor's
  Note trigger -- the same action with a single-chapter queue. This
  delivers the useful core of the user's "each scene could have its
  own refine button" idea without duplicating the whole review UI per
  chapter.
- The action is deliberately *not* added to the "More Refinement
  Options" menu -- run against every chapter it would be misleading;
  it only ever targets chapters the deterministic check flags.

### Declined, with reasons

- **AI-authored per-scene suggestion text in the panel itself**
  ("Scene 2: Introduce subtracting distances") -- would require an
  extra speculative AI call just to render the sidebar, and its
  output would sit as unsolicited standing commentary (the proactive-
  AI pattern declined in v4.18.0/v4.20.0). Instead the author gets the
  real thing one click later: the actual proposed rewrite, reviewable.
- **"Show Examples"** -- unspecified semantics; the Before/After
  compare already shows the concrete example that matters.
- **Full per-scene review blocks (per-scene metrics/consistency
  panels)** -- the AI Review Panel's metrics are book-level by design;
  per-chapter Editor's Note + the new grounding action already cover
  per-chapter needs without seven copies of the sidebar.
- **Click-any-paragraph Story Coach with missing-vocabulary lists** --
  re-affirms v4.20.0's decline: "missing: magnitude, displacement"
  requires a governed per-concept vocabulary that doesn't exist in
  Canon, and "this paragraph establishes curiosity" is an unverifiable
  mood claim. The selection popup already provides paragraph-scoped
  actions on real selections.

### Implementation

- `storyReview.ts` -- `concept_grounding` added to
  `ReviewRewriteAction` (+label, +whole-scene instruction; kept out of
  `STORY_REFINEMENT_ACTIONS`); new `chaptersMissingConcept()`.
- `StoryReviewStudio.tsx` -- `missingConceptIndices` memo;
  `startRefinement(action, onlyIndices?)`; Concept Grounding Coach
  sidebar card; per-chapter "Ground <Concept> here" quick action
  (Writing mode only, chapter-actions row wraps both triggers).
- `StoryReviewStudio.css` -- `.story-review-coach*`,
  `.story-review-chapter-actions`, `.story-review-ground-trigger`.

### Verification

- `npx tsc -p tsconfig.app.json --noEmit` + `npx tsc -b --force` --
  clean.
- CSS brace balance -- 114/114.

## v4.21.1 -- Approve Blueprint Phantom-Type Fix (bugfix)

### Request

Clicking "Approve Blueprint & Create Story" failed with "unknown
relationship type 'Relationship'" repeated once per scene. The user
diagnosed it as story creation emitting relationships with
`type: Relationship` instead of registered ontology ids, and proposed
checking the relationship factory in the publish path.

### Root cause (close to, but not exactly, the hypothesis)

The emitted relationship YAML was always correct -- `_build_batch()`
writes `type: "PART_OF_BOOK"`, which is registered in
`knowledge/ontology/relationship-types.yaml`. The bug was in
`_validate_batch()`: when it merges the not-yet-written batch entities
into a phantom Canon snapshot for pre-publish validation, it
constructed each `CanonEntity` with `type=entity_type` -- the batch
tuple's entity *kind* label ("Relationship", used for directory
routing) -- instead of the entity's own `data["type"]` field the way
the real `CanonLoader` does (`loader.py: entity_type =
data.get("type")`). Since `CanonEntity.is_relationship` is path-based
("relationships" in `source_path.parts`), every phantom relationship
still reached `RelationshipValidator`, which then read `.type ==
"Relationship"` and failed with "unknown relationship type" -- one
diagnostic per scene's PART_OF_BOOK relationship, blocking the
publish. So: right error, wrong suspect -- validation-snapshot
construction, not serialization. Latent since v4.8.0; surfaced now
because the v4.18-v4.19 fixes made this the first Approve run to
reach batch validation with a full AI-generated blueprint.

### Fix

`_validate_batch()` now constructs phantoms with
`type=str(data.get("type") or entity_type)` -- mirroring the real
loader exactly. Every batch entry (Book, LearningObjective, Scene,
Relationship) carries its own `"type"` in data, so the fallback is
purely defensive.

### Verification

- In-process reproduction against the real `RelationshipValidator`:
  a phantom PART_OF_BOOK relationship built the OLD way produces
  exactly 1 "unknown relationship type 'Relationship'" diagnostic;
  built the NEW way produces 0.
- `python3 -c "import ast; ast.parse(...)"` on
  `story_architect_service.py` -- clean.

## v4.21.2 -- Loader-Parity Regression Test for Batch Validation

### Request

Following the v4.21.1 fix, the user asked for a regression test that
specifically asserts `_validate_batch()` constructs phantom entities
with loader-equivalent semantics -- protecting every future
batch-publish workflow that validates not-yet-persisted relationship
entities, not just Story Studio.

### Implementation

`apps/studio/backend/tests/test_story_architect_batch_validation.py`
-- builds a minimal Book + Scene + PART_OF_BOOK batch shaped exactly
like `_build_batch()`'s output (same tuple layout, colliding with no
real Canon ids), runs it through the real
`story_architect_service._validate_batch()` (which loads the real
Foundation and runs the real default validator set over the merged
phantom snapshot), and asserts zero "unknown relationship type"
diagnostics. Before v4.21.1 this test fails with exactly one such
diagnostic carrying the kind label 'Relationship'; after, it passes.
Nothing is written to disk -- `_validate_batch()` only builds an
in-memory snapshot.

### Verification

- The invariant itself was proven in-sandbox at the validator level
  (v4.21.1's in-process reproduction: OLD construction -> 1 diagnostic,
  NEW -> 0).
- The pytest file is `ast.parse`-clean; the full test runs via the
  backend's own venv on the host
  (`.venv/bin/pytest tests/test_story_architect_batch_validation.py`),
  since this sandbox has no PyPI access and the venv is
  host-platform-specific.

## v4.22.0 -- Immersive Book Experience

### Request
Transform Book Studio (the "Books" nav studio, v0.71.0) from a metadata
dashboard into an immersive digital storybook: cover-led hero with stats and
actions, cinematic chapter journey, dedicated Reading Experience, Creative
Production Center, and Educational Intelligence -- with inspiring empty states
and an Apple Books / Pixar visual register.

### Core Release (shipped)
- **Bookshelf + Hero Section.** Horizontal bookshelf picker; cover-led hero
  (the first chapter illustration with a really-published ArtworkTake becomes
  the cover, else a typographic cover that says exactly how to earn a real
  one), title, concept/age/chapters-written badges, summary, and honest
  statistics: chapters, words, reading time (labeled derivation:
  `ceil(words/150)`), illustrations, characters, pages. Actions: 📖 Read Book
  (disabled with an explanatory title until at least one chapter has prose),
  ✍ Continue Writing (deep-link to Stories), and the existing Compile
  HTML + PDF for page-composed books.
- **Story Journey.** A numbered timeline of the book's real Scenes (both book
  shapes: Book 1's composed pages and the Story Architect's manuscript books,
  which point back via `Scene.book.id` and carry `draft` prose), each card
  showing the real `narrative_beat`, word count, illustration status,
  summary, `emotional_beat`, a published illustration when one exists, "Read
  from here", and the existing Artwork Studio deep-link.
- **Reading Experience** (`BookReader.tsx`). Full-screen serif reader over the
  real `draft` prose -- Story Review Studio's v4.20.0 book typography, chapter
  rail + prev/next + Escape, IntersectionObserver progress ("Chapter x of y"),
  published illustrations above their chapters, and an honest, inviting state
  for unwritten chapters.
- **Production Center.** Artwork track (published scene illustrations /
  chapters), Narration track (approved narrations / pages, page-composed books
  only), and Book Artifacts -- all ratios of real counts. The entire v0.71.0
  compile flow, artifact viewers, and per-page dependency checklist survive
  inside a collapsible "Pages & Composition" section.
- **Learning panel.** `educational_concepts` resolved case-insensitively
  against real Concept entities (surfacing the governed
  `kid_friendly_definition`), target age, character showcase (portrait images
  only when a portrait-slot Artwork has a really-published take -- the
  v1.27.0 `resolveLibraryPortrait()` discipline), and Related Stories from
  shared concepts/primary characters with a stated deterministic reason.
- New pure helper module `bookExperience.ts` (`resolveBookExperience()`),
  client-side over the already-loaded `scopedEntities`, mirroring
  `bookProfile.ts`'s no-network pattern. Chapters order by Scene id, which is
  story order for both hand-authored Book 1 and Architect-allocated scenes.

### Declined, with reasons
- **AI Story Director scorecard (star ratings + proactive suggestions).**
  Declined for the fourth time (v4.18.0/v4.20.0/v4.21.0): star ratings are
  fabricated scores, and proactive AI commentary violates the
  author-requested-only rule.
- **Pixar-style emotional arc curve.** Drawing a curve requires per-chapter
  emotional *intensity* values that no governed field provides; inventing
  them fabricates data. The real `narrative_beat`/`emotional_beat` text is
  shown on every chapter card instead.
- **Reading level, vocabulary complexity, curriculum standards, assessment
  availability.** No governed data source for any of them; the honest subset
  (concept definitions, target age) shipped.
- **Page-turn simulation, ambient audio, bookmarks.** Bookmarks need a
  persistence model this release doesn't add; page-flip and ambience are
  ornament that fights the distraction-free goal. Elegant continuous scroll
  shipped.
- **Per-chapter animation readiness.** AnimationDirections attach to Reels,
  not Scenes -- no deterministic per-chapter mapping exists.
- **In-page Generate Artwork/Narration/Animate buttons.** Generation stays in
  Artwork Studio behind its governance (readiness gates, identity lock,
  quality profiles); Book Studio deep-links instead, reusing the v1.9.2
  `selectEntity` + `setActiveSection` pattern.

### Verification
`npx tsc -b --force` x2 clean; CSS brace balance 119/119; className cross-ref
between BookStudio.tsx/BookReader.tsx and BookStudio.css (all classes
defined); real-data proof: NUM-BOOK-000005 resolves to 8 chapters in id
order, all drafted, 2,443 words, ~17 min reading time.

## v4.23.0 -- Living Universe Experience

### Request
Make the Stories landing (Story Mission Control) feel like stepping into a
living mathematical universe instead of a SaaS form: story-driven greeting,
cinematic featured hero with a quote, constellation hero selection, the
prompt box as center stage, visual inspiration cards, urgent Continue
Writing, filled white space, subtle motion, living hero inhabitants, and a
Living Universe summary panel.

### Core Release (shipped)
- **Story-driven welcome.** Under the existing time-of-day greeting, real
  story lines from `resolveWelcomeStoryLines()`: the real hero count ("19
  heroes of Numeria await.") and the real resumable adventure ("Vector is
  still waiting in 'Vector: Finding the Way Home'.") -- each line a
  checkable fact, plus a twinkling starfield behind the header.
- **Cinematic Featured Hero banner.** The compact spotlight card became a
  wide accent-tinted banner: large floating portrait, name, real `role`
  line, and the hero's own governed catchphrase (`voice.signature_line`,
  authored in the Character Voice Canon epic -- 19 of 20 heroes carry one),
  with "Write their story →". Still rotates by real calendar date.
- **Prompt box center stage.** Card retitled "What adventure do you imagine
  today?"; alongside the existing 🎙 dictation: ✨ Inspire Me (cycles the
  curated prompts into the box -- no AI call) and 📖 Browse Ideas (smooth-
  scrolls to the inspiration row).
- **Visual inspiration cards** (`VISUAL_INSPIRATION_PROMPTS`). Each curated
  prompt now carries its real hero + lesson label; cards show the hero's
  real published portrait (GeometricAvatar otherwise) and "Learn Vectors"-
  style lesson kickers.
- **Continue Journey card.** `resolveContinueJourney()`: "Chapter 8 of 8
  written", a genuine excerpt from the last drafted chapter's real prose,
  and "~17 min of story so far" (labeled `ceil(words/150)` derivation);
  button relabeled "Continue Journey →".
- **New Citizens of Numeria.** The recently-created strip became citizen
  cards with real readiness facts per hero: Portrait published / Awaiting
  portrait, Voice ready / Awaiting voice, Already in a story / Ready for a
  first adventure -- all computed from real Artwork/voice/Scene data.
- **Universe Today rail.** New right column (>=1180px) with real counts
  (Heroes 19, Books 5, Chapters 27, Illustrations 20, Voice takes,
  Animations) plus "N illustrations generated this week" from the one real
  creation timestamp this Canon records (`ArtworkTake.generation
  .requested_at`), and a Newest Illustration card serving the real latest
  published take via `mediaUrl("artwork-take", ...)`.
- **Heartbeat.** Twinkling header stars, gently floating featured portrait,
  fade-in on the newest illustration -- all inside
  `@media (prefers-reduced-motion: no-preference)`.

### Declined, with reasons
- **"The universe has grown / 3 new heroes / joined yesterday."** No
  CanonEntity carries a created-at date (gap documented since v4.5.0);
  growth deltas and join dates would be fabricated. Real counts and real
  id-order recency shipped instead.
- **★★★★★ Universe rating.** A fabricated score -- same rule that has
  declined the AI Story Director scorecard four times.
- **Animated galaxy hero-picker.** The Focus Cosmos (v2.2-v2.6) already IS
  the animated star-map entrance to Numeria, mounted at the root route; a
  second, competing galaxy implementation inside Mission Control would
  duplicate it. The hero grid keeps its portrait cards.
- **"17 minutes remaining."** No reading-position state exists to subtract
  from; the honest "~N min of story so far" derivation shipped.
- **AI-generated greeting copy.** Greeting lines stay curated + real-data
  templated; generating fresh copy per visit would be proactive AI.

### Verification
`npx tsc -b --force` x2 clean; CSS brace balance 160/160; className
cross-ref clean; real-data proof: 19 heroes / 5 books / 27 chapters / 20
published illustrations / 17 generated this past week / latest published
take NUM-ARTTAKE-000094 / 19 signature lines available.

## v4.23.1 -- Living Universe layout fix

### Root cause
v4.23.0's two-column rail keyed on a *viewport* media query
(`min-width: 1180px`). The Studio shell spends ~500px+ of the viewport on
the navigation rail and Production sidebar, so on a ~1300px-wide window the
query fired inside a ~740px content area: the fixed 300px rail squeezed the
main track to ~400px, every wide card (Featured Hero banner, prompt card)
overflowed horizontally underneath the rail, and positioned elements
(starfield header) painted over the rail cards -- the reported mess.

### Fix
Replaced the media-queried grid with a flex-wrap layout that sizes against
the space the component actually has: the main column needs >=560px and the
rail >=280px to sit side by side (container max-width 1096px); anything
narrower wraps the rail below the main column. Overlap is impossible in
both states. No TSX changes.

## v4.24.0 -- Story Galaxy Explorer

### Request
(Submitted as "v4.23.0 -- Story Galaxy Explorer"; renumbered -- v4.23.x
shipped as the Living Universe landing.) Transform the Story Galaxy Library
from a list into a living map: stories as stars inside galaxies with
per-galaxy personality, story-world cards, constellation lines from Canon
relationships, galaxy progress, per-story timelines, a Creative Observatory,
an inspiration wall, a living feed, and reading-path filters.

### Core Release (shipped)
- **Story Galaxy star map** (`StoryStarMap` in `GalaxyLibrary.tsx`). Inside
  any galaxy, every real Book renders as a glowing star on a deterministic
  golden-angle spiral (`storyStarLayout()` -- stable across visits, never
  random). Clicking a star selects that Book exactly like its card. The map
  uses the same filtered book set as the shelves, so filters shape the sky.
- **Constellation lines** (`storyConnections()`). Lines drawn only from real
  Canon fields: gold solid = shared primary Character, cyan dashed = shared
  educational concept, with an in-map legend and per-line tooltips ("Both
  star Detective Derivative"). Real-data proof: today's Canon yields 6 hero
  connections among Books 1-4 (all star Detective Derivative) and none for
  the Vector book -- an honest lone star in Linear Algebra.
- **Galaxy personality.** The map's nebula background tints with the
  galaxy's real accent (`GALAXY_ACCENTS`), the same 8-family palette every
  other galaxy surface uses.
- **Story World cards.** Cover ladder gained a strongest tier: a real
  published chapter illustration (`resolveBookIllustration()`, the v4.22.0
  logic) before the v4.7.0 hero-portrait / silhouette fallbacks; cards also
  carry a real production line (`bookProductionLine()`: "8/8 chapters
  written · 3 illustrated").
- **Creative Observatory.** The library's plain "Forge Story" button became
  an observatory banner: "The Story Architect is ready. Tell it your idea."
- **Living pulse.** The library header gained the starfield + the real
  "N illustrations generated this week" line (same `resolveUniverseToday()`
  source as v4.23.0 -- ArtworkTake.generation.requested_at, the one real
  creation timestamp in this Canon).
- **Reading paths.** Already substantially shipped in v4.6-v4.7 (galaxy
  drill-down, hero collections, series/hero/age/status filters, grade-band
  and newest/origin collections) -- documented here as the PRD's "different
  views over the same Story Galaxy," not rebuilt.
- Also closed a pre-existing v4.7.0 CSS gap (silhouette cover variant had
  no explicit rule).

### Declined, with reasons
- **Zoom-dependent level of detail.** With 5 real Books, zoom LOD is
  machinery without a payload; the map shows every story at once.
- **Bespoke per-galaxy particle systems** (flowing calculus light, crystal
  geometry, shifting probability patterns). Same decision as v4.14.1: the
  governed 8-family accent palette tints each galaxy; N bespoke animated
  systems are a maintenance surface without governed data behind it.
- **Completion percentage per galaxy.** Weighting words vs artwork vs
  narration into one % is an invented formula -- real counts shipped.
- **Prequel/sequel constellation lines.** No such relationship type exists
  in `relationship-types.yaml`; shared-hero and shared-concept lines are
  what Canon actually supports.
- **Reading level, curriculum band, last-updated on cards.** No governed
  data source (no created/modified timestamps on CanonEntity).
- **Hover multi-action overlay (Read/Animate/Narrate/Canon).** Those
  actions live behind other Studios' governed surfaces; wiring six
  cross-studio intents into a library hover is beyond this pass. Selecting
  a story keeps routing through the existing canvas.
- **Idea->Published timeline per story.** Book Studio's Production Center
  (v4.22.0) already is that surface; "Idea"/"Outline" stages also persist
  nowhere. The real production line on each card ships instead.
- **Illustrated inspiration wall + feed with join/publish events.** The
  visual inspiration cards shipped on the Stories landing in v4.23.0
  (duplicating them here declined); feed events beyond artwork generation
  need timestamps no entity carries.

### Verification
`npx tsc -b --force` x2 clean; CSS brace balance 118/118; className
cross-ref clean; real-data proof: 5 books -> 6 shared-hero connections
(Books 1-4 pairwise via Detective Derivative), Vector book correctly
unconnected; star layout deterministic by id.

## v4.25.0 -- Living Universe Atmosphere

### Request
No new functionality -- atmosphere: a living observatory sky, breathing
hero cards, Continue Journey that feels like opening a book, a greeting
that changes, universe celebrations, premium polish. "The release where
Numeria stops feeling like software and starts feeling like a place."

### Core Release (shipped)
- **Observatory sky.** The Stories header became a quiet observatory: a
  soft blue-violet nebula radial, the v4.23.0 twinkling stars, and two
  faint constellation polylines that fade in on load. Elegant, not
  game-like; whitespace and readability preserved.
- **Breathing Featured Hero.** The portrait now breathes -- an 8-second
  brightness cycle layered on the existing float -- and the banner gains a
  soft accent glow on hover. Tiny motion, enough to suggest life.
- **Continue Journey as a book.** The card gained a book-spine cover block
  (📖, canon-blue spine, page-edge shadow) that leans toward opening on
  hover, and the button now reads "Open Chapter 8 →" (the real last-written
  chapter) instead of a generic Continue.
- **Dynamic greeting** (`resolveLivingWelcomeLines()`). A pool of
  real-fact lines rotated deterministically by calendar date: hero count,
  the real resumable adventure (always kept when present -- it has an
  action), "N heroes are waiting for their first adventure" (real
  scene-participation scan: 10 today), and "A new illustration arrived
  from {hero} today/this week" (real ArtworkTake timestamp + Artwork ->
  character pointer: Gradient, 3 days ago, at ship time -- the PRD's own
  example line, honestly true). Curated subline rotation doubled to 10
  hand-written variations.
- **Universe celebrations, the honest version.** localStorage remembers
  the newest published take the author has seen
  (`LAST_SEEN_ILLUSTRATION_KEY`); when a different newest take appears on
  a later visit, a gold, dismissible "✨ New since your last visit" banner
  slides in once. First-ever visit stores silently. Client-side memory
  only -- the Canon is never asked to back an event it can't timestamp.

### Declined, with reasons
- **"Today in Numeria" event feed** (books published today, heroes joined,
  narration completed). Only ArtworkTake carries a creation timestamp;
  every other event type would be fabricated. The since-last-visit
  celebration and the illustration-arrival greeting line are the honest
  subset. (Recurring recommendation: a governed `created_at` on Canon
  entities would unlock the full pulse.)
- **Book-opening cinematic on Continue click.** A book-opening transition
  already exists on the Character -> Story path (v3.9.0); a second bespoke
  cinematic here is duplicate machinery. The card's book styling +
  hover lean ship instead.
- **Cloak/symbol animation inside portraits.** Portraits are flat images;
  animating cloth or per-hero symbols would require layered/rigged art no
  pipeline produces. Breathing brightness is what a flat image honestly
  supports.

### Verification
`npx tsc -b --force` x2 clean; CSS brace balance 180/180; className
cross-ref clean; real-data proof: 10 heroes awaiting first adventure;
newest published illustration resolves to Gradient, 3 days ago.

## v4.26.0 -- Creative Studio Identity & Navigation ("Creative Campus")

### Request
Unify every studio into one creative identity: department-based navigation,
studio personalities, creative vocabulary, living sidebar, atmosphere,
workspace memory, celebrations, and an identity audit -- explicitly no new
functionality.

### Core Release (shipped)
- **Creative Campus navigation** (StudioRegistry + StudioNavigation).
  `NavGroup` reshaped from software categories (universe/authoring/media/
  production) into creative departments rendered in creation-first order:
  Create (Hero Forge, Story Forge, Scene Planning, World Forge), Produce
  (Artwork Studio, the three Bibles, Quality, Book Studio, Story Reel,
  Animation Studio), Discover (Mission Control, Workspace, Explorer),
  Universe (Canon Studio, Canon Graph), Operations (Production,
  Diagnostics, Generation, Assets, Compiler). All 22 studios mapped;
  every routing key (`StudioSection` id) untouched.
- **Navigation personality.** Primary labels became the creative names
  ("Hero Forge -- Meet the legends", "Story Forge -- The Observatory",
  "Book Studio -- The publishing house", "Artwork Studio -- The art
  department", "Animation Studio -- The film studio", "World Forge --
  Cartography & galaxies", "Mission Control -- The universe today").
- **Living sidebar.** Departments collapse with localStorage memory
  (Operations starts collapsed -- available, de-emphasized; a collapsed
  department still shows its active studio so collapsing never hides where
  you are); a "Recently visited" strip remembers the last three studios;
  each department carries its accent (gold forges, purple production, cyan
  discovery, canon-blue universe, neutral operations) on its label and the
  active item's edge.
- **Department atmosphere.** The shell root gains
  `genesis-shell-dept-{group}`: one faint accent radial per department
  (Operations deliberately plain). Atmosphere, never graphics.
- **Observatory language.** "Browse Story Library" -> "🔭 Explore the
  Story Galaxy"; "Need inspiration?" -> "The Observatory Suggests";
  "Newest Illustration" -> "Fresh from the Art Department"; the library's
  empty shelf now invites ("This corner of the galaxy is waiting for its
  first adventure"). "New Citizens of Numeria" already shipped in v4.23.0.
- **Workspace memory** (PRD item 13, partial): collapsed departments +
  recent studios; joins the existing per-galaxy filter memory (v4.7.1) and
  reading-position-free honest state.

### Declined, with reasons
- **Creative Journey pipeline ribbon across studios.** Book Studio's
  Production Center (v4.22.0) and each studio's own readiness surfaces
  already express the pipeline where it's actionable; a global
  Imagine->...->Teach ribbon on every screen is decoration repeating
  itself. Revisit if a real cross-studio "current stage" model emerges.
- **Creative breadcrumb rework.** The galaxy view already breadcrumbs
  "Galaxy -> Series -> Book" (v4.7.1) and the shell has the project
  breadcrumb bar (v1.13.0); extending to "Chapter 8" depth requires
  chapter-level routing state the shell doesn't carry. Deferred.
- **Milestone celebrations (first book, portrait approved, animation
  finished...).** Same timestamp gap as v4.25.0: only ArtworkTake carries
  a creation time, so only the since-last-visit illustration celebration
  can be honest today. (Standing recommendation, fourth mention: a
  governed `created_at` on Canon entities unlocks the full set.)
- **Pinned favorites.** A preference-management UI (pin/unpin affordances,
  edit mode) for marginal value at 22 studios; recents cover the
  "reduce friction" goal.
- **Per-studio themed skins (parchment, leather, film-strip textures).**
  The PRD's own guardrail -- "No heavy graphics... Only atmosphere" --
  is better served by the accent-wash system than by texture packs that
  would fork the design system per studio.
- **Full identity audit as a single release.** Typography/spacing/
  component standardization is the standing design system (v0.53.0
  tokens + shared ui/ components) applied continuously; auditing all 22
  studios in one pass is a program, not a release. The conventions this
  session enforces (tones, tokens, motion gating, honest empty states)
  are that audit in practice.

### Verification
`npx tsc -b --force` x2 clean; CSS brace balance (nav 34/34, shell 23/23);
className cross-ref clean; registry proof: 22 studios -> Create 4 /
Produce 8 / Discover 3 / Universe 2 / Operations 5, ids unchanged.

## v4.27.0 -- Creative Campus Polish & Cohesion

### Request
Complete the Creative Campus: a 16-item craftsmanship pass -- design-system
audit, unified typography/cards/motion/color/icons, shared empty and
loading states, consistent headers/panels/status language, workspace
continuity, creative details, microcopy, and a permanent Studio Identity
Guide. Explicitly no new functionality.

### Core Release (shipped)
- **Department color tokens.** `--numeria-dept-{create,produce,discover,
  universe,operations}` formalized in `tokens.css` (color = context, never
  decoration); the v4.26.0 shell washes refactored from raw rgba to
  `color-mix` over the tokens; `NAV_GROUP_ACCENTS` documented as the
  hand-synced TS mirror.
- **Shared EmptyState component** (`ui/EmptyState`): one glyph, one
  inviting sentence, one primary action -- the codified "never No data"
  rule. Adopted in the Story Galaxy Library (both empty shelves, now with
  a real Forge action) and Book Studio ("The publishing house is ready."
  with an Open Story Forge action).
- **Creative details**, restrained and token-driven: galaxy book cards
  lift 2px on hover, the Book Studio hero cover lifts 4px with a half-
  degree tilt (a hardcover leaving the shelf), inspiration cards brighten
  3% -- all on `--numeria-transition-*` tokens, all gated behind
  prefers-reduced-motion.
- **STUDIO_IDENTITY_GUIDE.md** (item 16, the release's centerpiece): the
  permanent reference codifying departments and accent usage, tokens-are-
  law, typography (serif = storybook voice only), card behavior, the
  motion language, empty-state and status-language contracts, the
  honest-data prime rule (with the established localStorage keys and the
  created_at gap), microcopy vocabulary, icon rules, and interaction
  rules (deep-link pattern, Escape, collapse-never-hides-active, no fake
  loading).

### Declined, with reasons
- **One-shot 22-studio audit.** A program, not a release; the Identity
  Guide is the instrument that makes the audit continuous. Inconsistencies
  are corrected opportunistically whenever a surface is touched (as the
  v4.24.0 silhouette-cover fix demonstrated).
- **Themed loading language everywhere.** The PRD's own caveat governs:
  Studio's data loads are near-instant from the shared entity context;
  adding "Opening the observatory..." screens to fast operations
  manufactures waiting. Reserved (per the Guide) for real async gaps.
- **Status-label unification sweep.** Display labels mirror governed
  backend fields (CANON, approved, published); renaming them away from
  the fields they display would blur governance. The Guide codifies the
  existing mapping instead.
- **Workspace-continuity rework.** The persistent Navigator, per-galaxy
  memory, and active book/scene persistence (v1.13-v1.14, v4.7.1) already
  carry who/what/where; recents (v4.26.0) extended it. No rework needed.
- **Icon redesign.** The curated monochrome `Icon` set already has one
  weight and scale; the Guide records the emoji carve-out rather than
  redrawing a working system.

### Verification
`npx tsc -b --force` x2 clean; CSS brace balances (GalaxyLibrary 121/121,
BookStudio 122/122, StoryMissionControl 183/183, EmptyState 5/5); new
component exported through ui/index.ts; department tokens resolve to
existing palette tokens.

## v4.28.0 -- Seamless Creative Workflow

### Request
Make the space between studios disappear: every entity presents one
deterministic "next best action" from real Canon state (no AI, no invented
priorities), a workflow timeline shows where the entity stands, cross-studio
actions open with everything preselected, workspaces remember context, and
progress reads as real milestones -- never percentages.

### Core Release (shipped)
- **The next-step engine** (`resolveNextStep()` in `bookExperience.ts`),
  reference implementation on Book Studio. A fixed priority ladder over
  real state: unwritten chapters -> Write; written but unillustrated
  chapters *with a real SceneArtwork slot* -> Illustrate; page-composed ->
  Compile; else -> Read. Every recommendation carries its honest reason
  ("2 of 8 chapters have no prose yet."). Narration deliberately never
  becomes the button: no Studio surface records page narration (it's a
  CLI/production-job flow), and a next step that opens nowhere is a dead
  end -- it stays a milestone only.
- **One-click progression with real hand-offs.** The What's Next button
  performs the step: Write -> `selectEntity(book)` + Story Forge;
  Illustrate -> the v1.9.2 deep-link with the exact SceneArtwork
  preselected in Artwork Studio; Compile -> the real compile; Read -> the
  BookReader at chapter 1.
- **Milestones, not percentages** (`resolveMilestones()`): Story written
  (n/total), Chapters illustrated (n/total), Narration approved (pages,
  page-books only), Published to Canon (real `status`) -- ✓/○ with real
  counts. The "compiled" milestone is deliberately omitted: artifact state
  lives on disk, not in Canon, so the UI cannot honestly check it.
- **Creative journey strip** (`resolveJourneyStage()`): ✍ Story -> 🎨
  Artwork -> 🎙 Narration -> 📖 Published chips in the Book hero, current
  stage highlighted in the Produce department accent; the Narration stage
  only renders for books that actually have pages.
- **Workspace memory:** Book Studio reopens the last-opened book
  (`numeria.books.lastOpened`), joining the Stories/nav memory family.
- **Real-data proof of the ladder:** Books 1-4 -> "Continue writing --
  Chapter 1" (their pre-Architect Scenes carry production cards but no
  `draft` prose -- the reason line states exactly that); the Vector book
  -> "Read the book" (8/8 written, no illustration slots yet). Every
  recommendation checkable against the Canon.

### Declined, with reasons
- **A persistent cross-studio "Creative Director" panel.** Shipping the
  pattern per-entity first (Book Studio as reference) before mounting a
  global panel that would need a next-step resolver for every one of 22
  studios at once; the engine is a pure helper deliberately shaped for
  reuse when other studios adopt it.
- **Hero Forge / Artwork / Animation next-step cards.** Same pattern,
  different surfaces -- each needs its own honest ladder over its own
  state and its own hand-off wiring; follow-on releases, not this one.
- **"Resume exactly at Chapter 6" cross-session editor position.** Chapter-
  level cursor state persists nowhere; the Write hand-off resumes the
  *book* honestly (Stories' own persisted resume state then applies).
- **"Because your manuscript already introduces the mentor" style
  reasons.** That's content analysis (AI or fragile heuristics), not Canon
  state; reasons stay structural facts.

### Verification
`npx tsc -b --force` x2 clean; CSS brace balance 140/140; className
cross-ref clean; deterministic ladder proven against all 5 real books.

## v4.29.0 -- Creative Workflow Engine

### Request
Generalize v4.28.0's Book Studio recommendation into a platform
capability: a shared, deterministic, explainable, executable, honest
orchestration layer; Book migration with identical behavior; Hero Forge +
Artwork Studio resolvers; one shared recommendation card; deterministic
regression tests; architecture documentation.

### Core Release (shipped)
- **`src/workflow/` engine**: `WorkflowRecommendation` /
  `WorkflowResolver` contract + registry (`types.ts`); Book resolver
  adapting the *unchanged* v4.28.0 ladder (`resolveNextStep()` still owns
  it -- behavior identical, labels/reasons byte-for-byte); Hero resolver
  (portrait -> first story -> next story; voice = milestone by the same
  dead-end rule as narration); Artwork Studio resolver (surface-scoped:
  focus the lowest-id record without a published take -> Animation Studio
  when all published).
- **Shared `WhatsNextCard`** (components/workflow/): the v4.28.0 card's
  markup and CSS extracted verbatim; Book Studio migrated onto it (old
  inline card + `.book-next-step` CSS removed); mounted in Hero Forge
  (under the Hero Command Deck) and Artwork Studio (above the Browse
  gallery). Terminal states render "Everything is ready" with an
  executable action -- never "No recommendation".
- **Cross-studio hand-offs**: hero.portrait -> Artwork Studio with the
  hero preselected; hero stories -> Story Forge with the hero preselected;
  book.illustrate -> the exact SceneArtwork (v1.9.2 pattern);
  artwork.publish -> local gallery focus on the exact record;
  artwork.animate -> Animation Studio.
- **Deterministic regression tests**: `scripts/workflow.determinism.test.ts`
  + `run-workflow-tests.sh` -- 18 assertions executing the REAL resolver
  TS under `node --experimental-strip-types` (the workflow modules are
  deliberately erasable TS; vite 8's rolldown was unavailable under the
  sandbox mount's cold-file errors, and the strip-types runner needs no
  bundler at all). Covers every ladder rung, deep-link targets, milestone
  truth, terminal states, identical-state and order-independence
  determinism. All 18 pass.
- **`docs/architecture/CREATIVE_WORKFLOW_ENGINE.md`**: the permanent
  orchestration reference (contract, two resolver shapes, execution
  responsibilities, ladders, testing, future-Studio integration steps,
  boundaries).

### Declined, with reasons
- **Voice as a Hero recommendation.** Voice authoring lives inside Hero
  Forge itself; a "next step" deep-linking to the Studio the creator is
  already in performs nothing on click -- milestone instead (the PRD's
  own Honest rule).
- **`execute()` on the recommendation model.** The engine describes;
  hosting Studios execute. Local actions (compile, read, focus) need the
  host's own state/handlers, and governed actions must stay behind their
  Studios' surfaces -- an engine-owned execute() would either duplicate
  or bypass them.
- **Per-studio last-entity memory beyond Book Studio.** Selection
  persistence already exists via StudioContext/Navigator (v1.13-v1.14)
  and Book Studio's v4.28.0 key; additional keys follow as each surface
  adopts the engine rather than landing speculatively now.
- **Animation Studio resolver.** Its next step depends on reel/direction
  state served by backend endpoints, not the client entity list -- a
  resolver that guessed from partial data would violate honesty. Follows
  when its data is client-resolvable.

### Verification
`npx tsc -b --force` x2 clean; 18/18 determinism tests pass against the
real resolver code; shared-card className cross-ref clean; no stale
`.book-next-step` markup or CSS anywhere; Book Studio labels/reasons
unchanged from v4.28.0 (same underlying `resolveNextStep()`).

## v4.30.0 -- Creative Draft Manager

### Request
"Where's the story I was working on?" -- the landing shows only one
Continue card, so an unfeatured story feels lost. Add a Continue Creating
list, a dedicated My Drafts workspace covering every unfinished creative
asset (one place, one search, one Continue), and investigate the Vector
story's actual state.

### Investigation answer
The Vector story is the PRD's state 5: **published, simply not
featured** -- NUM-BOOK-000005 is a real CANON Book with 8/8 drafted
chapters. It vanished from the landing because (a) the Continue Journey
card is single-slot, pinned to the persisted resume book (Detective
Derivative), and (b) the old Drafts list deliberately excluded CANON
books. It was always in the Library and Book Studio. Both gaps are now
closed.

### Core Release (shipped)
- **`src/workflow/draftInventory.ts`** (`resolveDraftInventory()`): the
  Workflow Engine's inventory consumer -- "what was I working on?"
  answered by "what should I do next?" per item. Books (all, engine-staged;
  complete ones flagged `complete: true` and *kept discoverable* -- the
  exact Vector gap), incomplete Heroes (engine ladder), Artwork records
  without a published take, and draft VoiceTakes resolved through
  VoiceTake -> VoiceLine -> Character so Continue lands in Hero Forge
  (unresolvable chains skipped -- no dead-end buttons). Deterministic
  order: kind, then id.
- **My Drafts studio** (new `drafts` section, Discover department, "My
  Drafts -- Everything in progress"): search, kind filter chips with real
  counts, In progress / Finished sections, every card carrying its
  engine stage + structural reason + one-click Continue (v1.9.2 deep-link
  pattern), and an inviting EmptyState. Routing key added; no shell
  changes beyond registry + router case.
- **Landing "Continue Creating"**: the single-slot Continue Journey card
  keeps its hero moment; beneath it, every *other* unfinished book now
  lists with its engine stage and a Continue that either enters the
  story flow (stories intents) or deep-links, plus "📝 Show All Drafts"
  into the new studio. Replaces the old non-CANON-only Drafts list.
- **8 new determinism tests** (26 total, all passing against the real
  TS): inventory membership per kind, voice-chain resolution, orphan-take
  skipping, kind ordering, identical-state determinism, and
  complete-book discoverability.
- **Real-data proof:** today's Canon yields 4 unfinished books (+ Vector
  under Finished), 13 heroes in progress, 13 unpublished artwork
  records, 2 draft voice takes -- 33 real items, one place.

### Declined, with reasons
- **"Last edited 2 hours ago."** No entity carries an edit timestamp
  (created_at gap, standing recommendation); ordering is kind + id --
  the one real signal -- and never a fabricated date.
- **Story Visions / unapproved Blueprints in the inventory.** They are
  not persisted anywhere before Approve & Publish (documented since
  v4.14.0) -- there is honestly nothing to list. Persisting Architect
  sessions would be the enabling feature if wanted.
- **Animation takes.** No client-resolvable unfinished signal (same
  reason the Animation resolver was deferred in v4.29.0).
- **"Awaiting Review / Ready to Publish / Archived" filters.** The
  shipped filters mirror states that exist; these three name states no
  frontend-visible field distinguishes today.

### Verification
`npx tsc -b --force` x2 clean; 26/26 determinism tests pass; real-data
inventory proof above; new section registered without touching existing
routing keys.

## v4.31.0 -- Story Intelligence & Educational Authoring

### Request
Complete the educational Story Content Model (20 items): chapter learning
model, mathematical focus, learning arcs, vocabulary, misconceptions,
atmosphere bible, symbol canon, world building, guidance fields, a
deterministic Story Intelligence engine, readiness expansion, validators,
and permanent documentation. No generation changes, no engine changes.

### Core Release (shipped)
- **Chapter Learning Model** (`Scene.learning` governed block):
  mathematical_focus (exactly one primary objective), learning_objective,
  misconception, discovery_moment, key_takeaway, vocabulary
  [{term, definition}], real_world_connection. Spec in
  docs/architecture/STORY_INTELLIGENCE.md.
- **EducationalCompletenessValidator** (backend, opt-in, WARNING) --
  10 deterministic codes, every finding naming the exact missing Canon
  field and file. Run against the real Canon in-sandbox: 42 findings
  before authoring; 18 after (Books 1-4's back-catalogue scenes, the
  honest remaining gap and the promotion gate for default-enabling).
- **Vector book authored to the full model**: `learning` + `atmosphere` +
  `location` for all 8 scenes (NUM-SCN-000020..27), written from the real
  manuscript (position -> difference -> direction -> magnitude -> vector
  -> application -> symbol), plus the new Location entity NUM-LOC-000005
  "The Whispering Woods". Validator confirms 0 Vector findings; Canon
  loads with 0 errors.
- **Book Studio surfaces**: per-chapter learning rows in the Story
  Journey (mathematical focus, misconception, takeaway, 📍 location +
  atmosphere line; honest invitation when unauthored); book Vocabulary
  glossary assembled from real chapter entries; "Educational
  completeness" findings list (`resolveBookIntelligence()`, the client
  mirror of the validator); Story Readiness gained the "Learning model
  authored (n/total)" milestone.

### Declined, with reasons
- **Symbol Canon authoring.** Concepts carry no symbol field today;
  adding + authoring ~90 concepts' symbols/history is a content program.
  Field slot documented; the feather's -> ships as authored story
  content in Chapter 8's learning block.
- **Region layer (Story -> Location -> Region -> Galaxy).** Requires a
  new entity type -- excluded by the PRD's own out-of-scope list.
  Scene -> Location -> (Character.galaxy) is the honest chain today.
- **Formal 6-stage learning-arc fields.** Question/Discovery/Practice/
  Mastery map onto narrative_beat + discovery_moment + key_takeaway +
  the existing v0.46.0 transition_to_lesson; parallel stage fields would
  duplicate governed data.
- **Teacher/reader metadata blocks (grade band, duration, discussion
  topics, reading level...).** Documented as extension slots, deferred
  until a consuming Studio exists -- authored fields without consumers
  invite drift; reading time already ships as a labeled derivation.
- **Educational continuity (introduced -> reinforced -> mastered).**
  Meaningful once multi-concept arcs exist; today's books are
  single-concept, so the check would be vacuous.
- **Illustration/narration/animation guidance fields.** Already exist
  (v0.46.0 production cards); documented, not re-invented. Authoring
  them for the Vector book is the same back-catalogue pass as the
  learning blocks for Books 1-4.

### Verification
Validator executed against the real Canon (42 -> 18 findings, Vector 0);
Canon loads with 0 errors; ast.parse clean on both backend files;
`npx tsc -b --force` x2 clean; CSS 137/137; className cross-ref clean;
all 26 workflow determinism tests still pass with the new milestone.

## v4.32.0 -- Story Discovery & Emotional Engagement

### Request
Make every story impossible to ignore: governed Story Hooks shown before
metadata, cinematic featured presentation, moods/genre, journey previews,
suggested journeys, reader-vs-creator information, deterministic featured
selection, expressive galaxy stars, and discovery validation.

### Core Release (shipped)
- **Story Identity governed on Book** (`story_hook`, `genre`,
  `mood[]` from the 8-value governed vocabulary). All 5 real Books
  authored -- the PRD's own four hooks adopted verbatim, the Bridgeworks
  hook written to match. Spec: docs/architecture/STORY_DISCOVERY.md.
- **StoryDiscoveryValidator** (opt-in, 6 deterministic codes incl.
  unknown-mood vocabulary enforcement). Real-Canon run: 0 findings --
  ships green and guards the bar.
- **Featured Adventure banner** (library grid): deterministic newest
  published Book; cover illustration, hook in storybook italic, real
  beat-flow arc preview, genre/mood badges, hero portrait chips
  deep-linking to Hero Forge, Open action.
- **Hooks-first cards**: the story_hook renders directly under the title
  on every book card, before classification/metadata.
- **Stage-glowing galaxy stars**: star color from the Workflow Engine's
  real per-book stage (gold writing, purple illustrating, bright
  complete).
- **Suggested Journeys**: per-concept collection chips ("🌍 The World of
  Subtraction") derived from real educational_concepts, opening real
  filtered collections alongside the existing Newest/Origin/grade-band
  chips.
- **Book Studio**: the hook leads the hero, above the synopsis -- the
  same governed sentence reused.

### Declined, with reasons
- **Five-stage journey template (The Call -> ... )**: the real
  `narrative_beat` flow ships instead -- an invented template would
  overwrite governed beats with fabricated stages.
- **Mood-based recommendation engine**: moods display and journeys
  filter by concept; AI recommendations are the PRD's own out-of-scope.
- **Editorial curated collections**: still no Canon signal (declined
  since v4.6.0); concept journeys are the derivable subset.
- **Observatory conversational rewrite**: the landing already carries
  the prompt + Inspire Me + Continue Creating (v4.23/4.30); the library
  observatory banner's copy already asks the creative question.

### Verification
StoryDiscoveryValidator: 0 findings against the real shelf; Canon loads
0 errors; ast.parse clean; `npx tsc -b --force` x2 clean; CSS balances
(GalaxyLibrary 141/141, BookStudio 138/138); className cross-ref clean.

## v4.33.0 -- Character Presence & Living Universe

### Request
Make Numeria feel inhabited: governed Character Presence profiles
(greetings, phrases, mottos, beliefs), presence surfaced across Hero
Forge / Story Forge / Book Studio, hero-journey framing, character
moments, a presence engine + validator + permanent guide -- explicitly no
chatbots, no generated dialogue, fully deterministic.

### Core Release (shipped)
- **Presence governed on Character** (`presence` block: greeting,
  signature_phrase, motto, core_belief), complementing the existing
  `voice` block (which already carries the narrative-voice half --
  archetype/energy/pace/warmth/signature_line). **All 19 voiced heroes
  authored**, each in their established voice; the PRD's provided
  greetings and phrases adopted verbatim. Spec:
  docs/architecture/CHARACTER_PRESENCE.md.
- **CharacterPresenceValidator** (opt-in, 6 codes) -- ships green:
  0 findings, 0 load errors against the real Canon.
- **Presence Resolver** (`resolveCharacterPresence()`), the single
  parser every surface uses, with the governed fallback chain
  greeting -> signature_line -> invite.
- **Surfaces**: Hero Forge Presence identity card (under What's Next);
  Story Forge Featured Hero banner now speaks the greeting; Book Studio
  protagonist welcome above the synopsis ("Detective Derivative: 'I've
  been following mysterious changes all morning...'") + "Related
  Stories" -> "Continue the Journey"; the since-last-visit celebration
  speaks with the resolved character's signature_phrase.

### Declined, with reasons
- **Paired character dialogue (item 13).** Requires curated
  two-hero exchange Canon that doesn't exist; single-hero presence
  first, pairs when a governed exchange schema is authored.
- **Emotional-trait list (item 12).** Duplicates the voice block's
  governed energy/warmth/pace/archetype -- mapped, not re-invented.
- **Creative Director personality re-skin (item 9).** The What's Next
  card stays plainly deterministic: dressing engine recommendations in
  a hero's voice would imply the hero produced them -- a small
  dishonesty the presence model exists to avoid. Hero voices belong to
  hero surfaces.
- **Farewell / favorite expression / words-to-avoid fields.**
  Consumer-less today (no surface says goodbye); documented as
  extension slots per the fields-need-consumers rule.
- **Milestone messages beyond the illustration celebration.** Same
  timestamp gap as ever (only ArtworkTake carries requested_at);
  the celebration is the honest subset, now in character.

### Verification
CharacterPresenceValidator: 0 findings, Canon 0 load errors; ast.parse
clean x2; `npx tsc -b --force` x2 clean; CSS balances (BookStudio
141/141, CharacterStudio 170/170); all 26 workflow determinism tests
pass.

## v4.34.0 -- The Living Mathematical World

### Request
Transform Locations into first-class living places: identity, landmarks,
history, atmosphere, presence, residents, educational geography, a world
explorer, interactive maps, travel, timelines, galleries, world news, a
validator, and a permanent LIVING_WORLD.md -- governed, authored,
deterministic; no procedural worlds.

### Core Release (shipped)
- **Living Place model governed on Location** (subtitle, story_hook,
  educational_meaning, primary_concepts, landmark{name,meaning},
  atmosphere{mood/lighting/sounds -- STORY_MOODS vocabulary},
  history{founding,legend}, presence.greeting). **All 5 Locations
  authored**; PRD landmark names + greetings adopted verbatim where the
  place exists (Silver Telescope, Infinite Bridge, Arrow Trail; the
  three given greetings); the Endless Road and the Tide Ledger authored
  from each place's own canon description. Spec: LIVING_WORLD.md.
- **LivingPlaceValidator** (opt-in, 9 world.* codes) -- ships green:
  0 findings, 0 load errors, 5/5 places complete.
- **locationAtlas.ts pure resolver** (profile, chronicle, hero home,
  book geography, honest place illustration) + 8 new determinism tests
  (34/34 passing).
- **Surfaces**: World Forge gains the Mathematical Atlas (discovery
  cards + full place profile with greeting/landmark/history/atmosphere +
  resident/book/connection navigation); Book Studio hero shows "Set
  in ... journeying through ..." from chapter settings; Featured
  Adventure names its setting + landmark; Hero Forge presence card
  gains the governed Home row.

### Declined, with reasons
- **Interactive geographic map / galaxy->region->location drill (items
  6-7).** No governed coordinates or region membership exist; drawing a
  map would invent geography. The atlas is card-based; the existing
  star map and WorldMap stay. Revisit when placement is authored Canon.
- **Travel routes as typed relationships / story travel distance (items
  9, 11).** Only `related_locations` is governed -- surfaced honestly as
  "Connected places". Roads/rivers/portals and distances have no Canon;
  deferred until a governed route schema is authored.
- **Living World timeline + "Universe Today" narrative news (items 12,
  17).** The standing timestamp gap: only ArtworkTake.requested_at is
  governed, so "Derivative returned to the Observatory" would be
  fiction presented as news -- the PRD's own rule ("Never invent news")
  decides this. The one honest event (since-last-visit illustration,
  in-character since v4.33.0) stays.
- **Seasonal/time-of-day atmosphere matrix, climate, musical identity,
  color palettes (items 3, 13).** Consumer-less fields today (no
  surface renders seasons or plays place music); deferred per the
  fields-need-consumers rule. Mood/lighting/sounds shipped because the
  atlas renders them.
- **World Gallery auto-assembly beyond artwork (item 14).** Artwork
  resolves honestly via scenes set at the place; voice/animation/music
  have no location linkage in Canon.
- **Region/Galaxy re-model.** Regions remain their own entities
  (World Forge already renders them); binding locations to regions
  needs authored membership.

### Verification
LivingPlaceValidator 0 findings, Canon 0 load errors; `npx tsc -b
--force` x2 clean; CSS balances (WorldStudio 99/99, BookStudio 143/143,
GalaxyLibrary 142/142); className cross-refs 1:1; determinism suite
34/34 (8 new atlas tests).

## v4.35.0 -- Scene Context & Assisted Story Direction

### Request
Make the Scene page an actionable hub: real character/location/timeline
resolution (no placeholders), navigational cards, Story Director
findings with a Help Me flow (proposal -> review -> validate -> write),
clear deterministic-vs-AI distinction, de-emphasized health score,
"help with all findings".

### Core Release (shipped)
- **All three placeholders eliminated.** Characters card resolves
  governed `participants` (portrait when published, signature phrase,
  "Open Hero ->" deep link); Location card resolves the governed
  setting through the Living World (greeting, primary concept,
  landmark, "Open in World Forge ->"); Story Timeline lists real
  sibling scenes, current-marked and clickable. Honest empties where
  Canon is silent; Region not shown because Region isn't governed.
- **sceneContext.ts** pure resolvers + 4 determinism tests (38/38).
- **SceneDirector** (frontend) + **scene_context backend**
  (models/service/router, `/api/scenes/{id}/assist` +
  `/apply-context`): five field-targeted findings, each with Help Me;
  AI proposals grounded in the scene's real Canon context; the
  location proposal is derived (most-common sibling setting) -- the
  model never picks Canon IDs; accepted values pass deterministic
  validation (bounded text, STORY_MOODS vocabulary, existing Location
  id) before a targeted YAML write; failures return diagnostics and
  write nothing. AI-unconfigured -> honest 503, findings still work.
- **Findings over scores**: the 80/100 Story Health ring removed from
  DirectorPanel (penalty sum, not a governed formula); both surfaces
  lead with "Review needed - n findings" / "All clear".
- Spec: docs/architecture/ASSISTED_STORY_DIRECTION.md.

### Declined, with reasons
- **"Help With All Findings" (item 11).** The PRD's own precondition
  ("once individual assistance works reliably") isn't met until this
  release has been used; single-finding flow ships first, the batch
  proposal set is the natural v-next.
- **Per-character role-in-scene lines (item 1).** No governed role
  field exists on participants; showing the governed signature phrase
  instead of inventing roles.
- **Concept/artwork portal cards (item 3, partially).** Characters,
  Location, Book, and sibling Scenes are portals now; Concept and
  Artwork already navigate from other Scene surfaces (Learning panel,
  Artwork Studio deep links) and were left to their existing homes
  rather than duplicated.
- **Full-canon validator run on accept (item 10).** Loading the whole
  Canon + registry per keystroke-level write is disproportionate; the
  apply path runs the same deterministic field rules the validators
  encode (mood vocabulary, dangling-reference refusal, bounded text).
  The opt-in validators still audit the result on the next sweep.

### Verification
Backend proven against real Canon in-sandbox: location proposal for
Scene 1 derives Observatory of Change (5 sibling scenes); 7-line real
grounding context; all validation rules block bad writes (empty text,
non-vocabulary mood, dangling location) and pass good ones; apply
persists the field and leaves every other key intact (run against a
temp copy -- real Canon untouched); AI endpoints gate with a clear 503
when unconfigured. ast.parse clean; `npx tsc -b --force` x2 clean; CSS
balances (StoryStudio 104/104, SceneDirector 23/23); className
cross-refs 1:1; determinism suite 38/38; zero "will appear here"
strings remain in StoryStudio.tsx.

## v4.36.0 -- Intent-Correct Discovery Links

### Request
Bug + product-definition gap: the Observatory Suggests cards' lesson
labels ("Learn Vectors", "Discover Derivatives") routed into the AI
Story Architect with the story-seed text -- the label said *learn*, the
action said *author*. New contract: CTA wording must match destination
semantics.

### Core Release (shipped)
- **The inspiration card now hosts two honest actions.** The story
  seed is explicitly labeled "Use this idea ->" and (only that click)
  opens the Story Architect with the prompt, exactly as before. The
  lesson label is its own CTA that opens the *real Canon Concept* in
  Universe Explorer: Learn Vectors -> NUM-CON-000079 Vector; Discover
  Derivatives -> NUM-CON-000001 Derivative; Learn Fractions ->
  NUM-CON-000021 Fraction; Understand Limits -> NUM-CON-000006 Limit.
- **Governed mapping, deterministic resolution.**
  `VisualInspirationPrompt.conceptName` names the exact Canon Concept;
  `resolveLessonConcept()` resolves it by exact name (lowest id on
  ties) against the live entity list -- if the Concept disappears, the
  button disappears with it.
- **Honest fallback.** "Explore Graph Theory" has no Graph Theory
  Concept in Canon, so its label renders as plain text -- per the
  dead-end rule, no button may promise a destination that doesn't
  exist. Authoring the Concept later lights the link up with a
  one-line `conceptName` edit.

### Declined, with reasons
- **Dedicated concept learning pages.** Explorer already renders the
  selected Concept with its Canon connections; a bespoke
  concept-destination surface is a product decision beyond this
  navigation fix (and the PRD explicitly blesses the Explorer-focused
  fallback).
- **Authoring a Graph Theory Concept to unlock the fifth link.**
  Concept authoring is curriculum content work, not a routing fix;
  the honest plain-text fallback covers it until the Canon grows.

### Verification
Real-Canon check: 4/5 lesson labels resolve to real Concept ids (table
above), Graph Theory correctly falls back; `npx tsc -b --force` x2
clean; CSS balance 189/189; new className cross-refs 1:1; card
structure valid (no nested buttons -- the card is a div hosting two
independent buttons).

## v4.37.0 -- The Concept Codex

### Request
("One thing I'd build next") Universe Explorer should stop answering
only "what is a Vector?" and answer "show me everything about
Vectors" -- stories, heroes, places, vocabulary, misconceptions,
discovery moments, artwork, books, grade bands. The Explorer becomes
the encyclopedia of the Mathematical Universe.

### Core Release (shipped)
- **resolveConceptCodex()** (`UniverseExplorer/conceptCodex.ts`, pure,
  4 determinism tests -- suite 42/42): from one Concept, derive from
  the Canon graph -- teaching scenes (Scene.concepts), their books,
  heroes (participants, first-appearance order), Living World places,
  learning-block vocabulary (dedup by term), misconceptions (concept's
  own common_misconceptions + scene learning.misconception lines),
  discovery moments, published-illustration count (honest image rule),
  and books' governed target_age ranges. Derived, never curated;
  never AI.
- **Explorer inspector becomes the encyclopedia entry.** Selecting a
  Concept replaces the canned "Explore this entity's canon details..."
  line with the real kid-friendly definition + Codex sections -- every
  row a portal (books -> Book Studio, scenes -> Story Forge, heroes ->
  Hero Forge, places -> the Mathematical Atlas). A concept no scene
  teaches says so honestly and explains how the entry will assemble
  itself.
- **Deep links now land.** Explorer adopts the studio-wide selection
  on arrival, so v4.36.0's "Learn Vectors" opens Explorer *focused on
  Vector* (it previously selected in context but opened blank).
  Locations also now route to World Forge from Open Studio -- the same
  intent-correctness rule.
- **Canon correction (found by building this).** All 8 Vector-book
  scenes declared concept NUM-CON-000012 (*Subtraction*) -- the Vector
  CHARACTER's number (NUM-CHR-000012) mistakenly reused as a concept
  id at authoring time. Corrected to NUM-CON-000079 (Vector); Canon
  reloads 0 errors. The Codex's own graph assembly is what exposed
  the miswiring -- encyclopedias are audits.

### Real-data proof (the Vector Codex, live Canon)
8 scenes · book "Vector: Finding the Way Home" · hero Vector · place
The Whispering Woods · 6 governed vocabulary terms (direction,
magnitude, displacement, difference, distance remaining, arrow symbol)
· 10 misconceptions · 8 discovery moments.

### Declined, with reasons
- **Animation section.** AnimationDirection targets reels, not scenes
  or concepts -- no honest linkage exists yet; no invented counts.
- **Curriculum grade-band labels.** Books carry governed target_age
  ranges (shown as "Ages n-m"); mapping onto the curriculum band names
  duplicates resolveGradeBand and belongs to a backend-resolved page
  if the Codex ever grows one.
- **A bespoke concept page outside Explorer.** The inspector-as-entry
  keeps one navigation model; a dedicated route is a future product
  decision.

### Verification
Determinism suite 42/42 (4 new codex tests); real-Canon spot check
above (python mirror of the resolver); Canon 0 load errors after the
concept-id correction; `npx tsc -b --force` x2 clean; CSS balance
66/66; className cross-refs complete.

## v4.38.0 -- Contextual Writing Workflow

### Request
Separate Create (Story Vision) from Continue (existing Book): Continue
Writing must resolve the exact chapter and open a focused writing
workspace with all governed context loaded -- never Story Vision;
deterministic resolver + deep-link contract + memory + AI drafting
from existing context + explicit structural revision + tests + docs.

### Core Release (shipped)
- **The bug, precisely**: no writing surface existed for an EXISTING
  scene -- "continue" paths landed on the Scene detail page or Mission
  Control, one click from the Story Architect. Now continuation lands
  in the new **Chapter Writing Workspace**: Book / "Chapter N of M" /
  title header, manuscript-first editor (word count, unsaved marker),
  Canon context rail (hook, synopsis, beats, participants + signature
  phrases, Living World setting, learning block), prev/next chapter
  nav with unsaved-change protection, Not Started/Draft status (the
  only governed states).
- **resolveWritingTarget()** deterministic ladder (requested ->
  persisted-if-unwritten -> first unwritten -> review-final ->
  revise-structure) + 9 tests (suite 51/51), including the invariant
  test "Continue Writing can never mean Story Vision".
- **One contract, every entry point**: Book Studio What's-Next
  `book.write` and My Drafts book cards hand off via
  `setPendingWrite()` (sessionStorage, one-shot); Mission Control's
  Continue Journey/Build-with-AI-on-existing-book intents and the
  toolbar Continue Writing button route through the same resolver.
  `rememberWritingScene()` persists the resume destination.
- **Targeted saves + grounded AI**: backend `draft` field added to the
  v4.35 assist/apply contract -- Save writes only `Scene.draft` after
  validation; Draft with AI grounds in 12 real context lines (proven
  against the PRD's own example, Book 2 "The Bridge That Never
  Lies") with an explicit no-replanning instruction; proposals carry
  the established provenance labeling and never touch Canon until
  inserted AND saved.
- **Explicit structural revision**: "Revise Story Structure" in the
  workspace is the only door back into the Architect.
- Spec: docs/architecture/CONTEXTUAL_WRITING_WORKFLOW.md.

### Declined, with reasons
- **Ready for Review / Approved scene states (item 14).** No governed
  Scene field backs them -- the PRD's own rule ("use only states
  genuinely backed by Canon") decides; Not Started/Draft only.
- **URL-based routing (item 9).** The app has no router; the contract
  ships as persisted state (sessionStorage handoff + localStorage
  resume), which satisfies reload/cross-studio/resume. True URLs are
  an app-architecture change.
- **In-workspace review/approval flow (item 16).** StoryReviewStudio
  (v4.16) remains the review surface; wiring it into this workspace
  is follow-up, not workflow correctness.
- **Homepage (Dashboard) Continue Journey rewire.** Story Forge's own
  Continue Journey follows the contract; the Universe Dashboard's
  Smart Continue still routes to Stories where the pending-write
  path picks up -- dedicated wiring deferred.

### Verification
Determinism suite 51/51 (9 new writing tests, invariant locked);
backend draft field proven in-sandbox on NUM-SCN-000007 (12 grounding
lines incl. story hook + beats; empty draft blocked; targeted persist
leaves beats/summary/book intact -- temp copy, real Canon untouched);
`npx tsc -b --force` x2 clean; CSS balance 27/27; className cross-refs
complete.

## v4.38.1 -- Stories Tab Truth + Open Story Contract (bugfix)

### Bugs (from user screenshots)
1. Hero Forge's Stories tab showed Vector's published book as "0
   scenes" with "No resolved Scene participation": participation
   resolved ONLY through FEATURES_CHARACTER relationship entities,
   which Book 5's scenes were authored without -- even though all its
   scenes carry Vector in the governed `participants` list.
2. "Open Story in Story Forge" landed on the Mission Control landing
   ("Fresh from the Art Department"), not the drafted story.

### Fixes
- `storyAppearances` now resolves the governed source of truth first:
  every Scene whose `participants` names the hero, unioned with the
  relationship-derived list (dedup by id, ordered). Vector: 0 -> 9
  scenes (8 Book-5 chapters + his standalone draft scene
  NUM-SCN-000019).
- `handleBookTransitionComplete` follows the v4.38.0 contract:
  `setPendingWrite(bookId)` before navigating, so Story Forge's
  writing resolver opens the exact chapter directly.

### Note
NUM-SCN-000019 ("The Boy Who Always Knew the Way") is a standalone
draft scene (no book pointer) from an earlier blank-start session; it
entered version control with v4.37.0's scenes sweep. Left in place --
it is honest draft Canon, discoverable via My Drafts.

### Verification
tsc x2 clean; determinism suite 51/51; real-data check: 9 scenes name
Vector in `participants`.

## v4.38.2 -- The Last Subtraction (Canon correction + Architect hardening)

### Bug (user diagnosis, correct on all counts)
The Concept Grounding Coach warned "Subtraction is never mentioned in
9 of 9 written chapters" on the Vector book. Not a writing problem --
the same NUM-CON-000012/NUM-CHR-000012 miswiring class as v4.37.0,
surviving in exactly the user's predicted spot #3:

- `NUM-LO-000005` (the textually-correct vector learning goal) had
  `teaches.concept: NUM-CON-000012 (Subtraction)` -> corrected to
  `NUM-CON-000079 (Vector)`.
- Book 5's `educational_concepts: [subtraction]` -> `[vector]`.
- Audited the rest of the list: Scene 19 carries no concepts;
  no relationship entity ties NUM-CON-000012 to Vector
  (REPRESENTED_BY correctly links NUM-CON-000079 <-> NUM-CHR-000012);
  the Coach checks only the single PRIMARY concept per chapter, so
  the suspected "union of all concepts demanded in every chapter"
  bug does not exist -- the wording was honest, the metadata wasn't.

### Root cause + systemic fix
Vector guards nothing via GUARDED_BY, so his blueprint session's
model context offered only the first 30 generic concepts --
NUM-CON-000079 never appeared, and the model picked the hero-numbered
NUM-CON-000012. `_guarded_concepts_for_hero()` now also resolves
`REPRESENTED_BY` edges, so every hero's own concept is always offered
with "strongly prefer" -- this mistake is structurally unrepeatable
for represented heroes.

### Verification
Canon reloads 0 errors; LO-5 teaches {NUM-CON-000079, Vector}; zero
NUM-CON-000012 references remain in scenes/books/learning-objectives/
relationships; REPRESENTED_BY proof: NUM-CON-000079 -> NUM-CHR-000012
resolves for the architect; ast.parse + tsc clean.

## v4.39.0 -- Hero Identity Studio

### Request
Make every core Character identity field editable through Hero Forge
(Identity tab, Age Range vocabulary, identity/appearance separation,
downstream consumption, readiness, validator, search filters, docs) --
governed authoring, no creative generation.

### Core Release (shipped)
- **Identity tab** in the Hero Command Deck (after Overview): the one
  governed editing surface. Editable: title, role, species (new),
  age_range (new, governed vocabulary), galaxy (validated against
  real Galaxy entities), presence.motto. Completion meter ("n of 3
  required fields" + missing list), age-range change-impact notice
  (informational only -- nothing regenerates), Used-by panel.
- **Backend**: /api/characters/{id}/identity targeted validated
  writes + /identity/vocabulary (the vocabulary's single source) --
  same validate-before-persist contract as v4.35. Sandbox-proven on
  a temp Canon copy: vocabulary enforcement, real-galaxy check,
  targeted writes leave every other field (incl. presence.greeting)
  intact.
- **Derived stays derived**: Primary Concept (REPRESENTED_BY), Home
  (Location residency), Status render read-only with sources named.
- **HeroIdentityValidator** (opt-in, 6 codes). Ships with the honest
  backlog: 38 findings (19 missing age ranges -- the new field, per
  the no-guessed-values migration rule; 2 titles; 14 homes; 3
  concepts).
- **Story Architect consumes age_range** automatically ("write
  dialogue and behavior for this age; do not restate it").
- Spec: docs/architecture/HERO_IDENTITY.md.

### Declined, with reasons
- **Name editing.** Renames cascade through directory names and every
  Canon reference -- a migration operation, not a form field.
- **Home/Concept/Constellation as editable Character fields.** Home
  and Concept have single sources elsewhere (Location residency,
  REPRESENTED_BY) -- duplicating them contradicts the release's own
  core principle; no governed per-hero constellation field exists.
- **Artwork/Voice/Animation prompt wiring.** Each is a separate
  prompt-contract change; HERO_IDENTITY.md binds them to resolve (not
  duplicate) age_range when they next change. Architect wired now as
  the proof of the pattern.
- **Hall of Heroes age filters (item 12).** The library filter system
  is its own surface; filtering on a field 0/19 heroes carry today
  would render an empty control -- natural follow-up once age ranges
  are authored.
- **Per-edit provenance records (item 10).** The standing Canon
  audit/timestamp gap; git history is the provenance today.
- **Authoring the 19 age ranges.** The PRD's own migration rule: no
  guessed values -- ages are the creator's call, and the validator +
  completion meter now make the backlog explicit.

### Verification
Backend sandbox proof (temp copy, real Canon untouched): vocabulary
8 ranges + 10 real galaxy slugs; bad age/galaxy blocked; targeted
age_range + presence.motto writes persist with all sibling fields
intact. Validator real-Canon run: 38 findings, breakdown above.
ast.parse clean; `npx tsc -b --force` x2 clean; CSS balance 19/19;
className cross-refs 1:1; determinism suite 51/51.

## v4.39.1 -- Canon Cache Invalidation After Targeted Writes (bugfix)

User-reported: accepting a Story Director suggestion showed the value
was accepted, yet the warning finding stayed and nothing visibly
changed. Root cause: `GraphService.graph()` is an `lru_cache`d Canon
load, and the targeted-write services introduced in v4.35/v4.39
(`scene_context_service`, `hero_identity_service`) wrote YAML without
invalidating it -- unlike `creator_service` and
`story_architect_service`, which already call
`graph_service.refresh()` after writes. The accept DID persist to
Canon; every subsequent fetch just served the pre-write snapshot, so
the finding recomputed as "missing" and the saved confirmation was
wiped by the stale refresh. Affected: Story Director accepts, Chapter
Writing Workspace draft saves, Hero Identity saves.

Fix: both services now call `graph_service.refresh()` after every
successful write -- the platform contract is explicit: **any service
that writes Canon YAML must invalidate the graph cache.** Frontend:
SceneDirector's transient state now resets on scene *id* change (not
object identity), so the "Saved to Canon" confirmation survives the
refresh, and it now names the exact field written plus a preview of
the saved value. With fresh data, the finding disappearing is the
truthful signal that the gap is closed.

## v4.39.2 -- Stories Tab "Continue Writing" Lands in the Writing Workspace (bugfix)

User-reported: the Story Forge panel's "Continue Writing" buttons (on
a hero's Stories tab) dropped the learner on Story Mission Control
instead of the chapter's writing workspace. Cause: Character Studio
has two open-a-book paths -- the Story Invitation cinematic
(`handleBookTransitionComplete`, fixed in v4.38.1) and the Stories
tab's quick-open (`handleQuickTransitionComplete`), and only the
first set the `setPendingWrite` handoff that Story Forge's writing
resolver consumes. Fix: the quick-open path now sets the same
handoff, so both doors keep the v4.38.0 invariant -- Continue
Writing resolves to the exact chapter, never Mission Control, never
Story Vision.

## v4.40.0 -- Manuscript Book Compile (Draft to Production)

### Request
"How do I productionize it -- it is still in Draft." The full
manuscript of *Vector: Finding the Way Home* was written (all 8
scenes drafted), yet no production artifact could be made from it.

### Root cause
Two book models existed with no bridge. The v0.70 compile pipeline
requires `page_ids` -> BookPage entities, each with published
artwork + narration + layout (the fully-illustrated picture-book
form). Books authored through the Story Architect keep their prose
in Scene.draft -- text-complete, but structurally invisible to the
compiler. "Draft" wasn't a status to advance; the path out of Draft
was missing.

### Core Release (shipped)
- **`books/manuscript.py`** -- deterministic manuscript compile for
  Scene-draft Books: chapters = the Book's Scenes in id order, text =
  each Scene's real draft (paragraphs split on blank lines, poetic
  single line breaks preserved). All-or-nothing: any unwritten Scene
  fails the compile with one `manuscript.unwritten-scene` ERROR per
  gap -- a manuscript with a missing chapter is worse than none.
  Outputs `manuscript.html` (styled, printable), `manuscript.pdf`
  (text-flow PDF on the v0.70 `_PdfWriter`, page numbers, wrapped
  Helvetica), and `manuscript.manifest.json` (per-chapter scene id,
  word count, draft sha256). Distinct filenames so the manuscript
  and the eventual picture book coexist per Book.
- **Routing by real shape** in both call sites -- `forge book
  compile` and Book Studio's Compile action: `page_ids` -> picture
  book; Scene-draft -> manuscript. One button, both production forms.
- **PNG filter support in the picture-book PDF decoder** (found
  during regression): real provider-generated published artwork uses
  standard PNG row filters (Sub/Up/Average/Paeth), which the v0.70
  filter-0-only decoder rejected -- Book I's PDF compile was broken
  with real published illustrations. All five reverse filters now
  implemented (still 8-bit RGB truecolor only, pure deterministic
  byte arithmetic).

### The Draft-to-Production path (the workflow answer)
1. **Write** -- Scene drafts in the Chapter Writing Workspace
   (Draft is the manuscript state; it is not a gate to unlock).
2. **Compile the manuscript** -- Book Studio Compile (or `forge book
   compile <id>`): the first real production artifact, available the
   moment writing finishes.
3. **Illustrate** -- Artwork Studio scene-illustration mode per
   scene: generate -> review -> approve -> publish (human-gated).
4. **Narrate** (optional) -- voice narration takes.
5. **Picture book / Reel** -- the fully-produced forms, via BookPage
   composition and Story Reel export, as assets are published.
6. **Track** -- a Production entity rolls up readiness and next
   steps in Production Studio.

### Declined, with reasons
- **Embedding published scene illustrations into the manuscript.**
  None exist yet for these books; when they do, the illustrated form
  is the picture-book pipeline's job -- duplicating partial artwork
  logic into the manuscript would blur the two production forms.
- **A governed "Approved" state for scene text.** v4.38's decision
  stands: draft presence is the only genuinely-backed text state;
  the compile itself is the meaningful production gate.
- **Auto-creating a Production entity per book.** Production
  tracking is an explicit creator choice (`forge production create`).

### Verification
Real Canon: NUM-BOOK-000005 -> 8 chapters, 2,443 words, 10-page PDF;
NUM-BOOK-000006 -> 7 chapters; both x2 byte-identical (html/pdf/
manifest sha256 equal). Negative: NUM-BOOK-000002 (0 drafts) fails
with 4 unwritten-scene errors, writes nothing. Regression:
NUM-BOOK-000001 full picture-book compile (html+pdf, 15 files) x2
byte-identical -- now *passing* with the real published 1024x1024
takes (decoded 3,145,728 RGB bytes exactly). ast.parse clean.
