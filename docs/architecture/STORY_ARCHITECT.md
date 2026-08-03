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
