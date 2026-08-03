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
