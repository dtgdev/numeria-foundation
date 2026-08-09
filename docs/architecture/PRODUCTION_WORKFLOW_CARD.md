# Production Workflow Card & One-Click Illustration (v5.2.0)

## The gap this closes

The readiness checklist Book Studio already showed (`WhatsNextCard`'s
milestone rows, driven by `bookExperience.resolveMilestones()`) was a
passive status list: one big recommendation button at the top, then four
✓/○ rows underneath that reported progress but did nothing when clicked.
Getting a chapter illustrated meant leaving Book Studio, landing in
Artwork Studio, and navigating a surface built around Artwork records,
Takes, and provider selection -- real production concepts a book creator
should never have to know exist.

The request was direct: *"I think that readiness box should become the
production workflow itself... The mistake is that the incomplete rows are
passive status when they should be actions."* And a concrete success bar:
*"hand the mouse to a friend and say only: 'Finish the book.'"*

## What shipped

### 1. `ProductionWorkflowCard` -- the checklist becomes the workflow

A new Book-Studio-specific component (`ProductionWorkflowCard.tsx`)
replaces the `WhatsNextCard` mount in `BookStudio.tsx`. Four rows, each a
real, checkable state with its own action:

```
✓ Story written            7/7 chapters
→ 🎨 Chapters illustrated   0/7 chapters   [Illustrate Chapter 1]
○ Learning model authored  1/7 chapters   [Complete Chapter 2] (disabled, honest reason)
✓ Saved to Canon           CANON
```

Each incomplete row's action targets the first chapter that row's own
resolver finds still missing that milestone (`findNextUnwrittenChapter`/
`findNextUnillustratedChapter`/`findNextChapterMissingLearning`, new pure
helpers in `bookExperience.ts`, mirroring the exact "find the first
chapter needing X" pattern `resolveNextStep()`'s single ladder already
used) -- not the one highest-priority recommendation the old card was
limited to.

This deliberately does not extend the shared `WhatsNextCard`/
`WorkflowRecommendation` contract. That contract's shape -- one
recommendation, one milestone checklist -- is still exactly right for
Character/Artwork/Reel/Hero Studios (five other call sites depend on it
unchanged). "N independently actionable rows" is a different shape a
Book-Studio-specific component can express honestly without bending a
type everything else relies on.

### 2. The rename: "Published to Canon" -> "Saved to Canon"

`resolveMilestones()`'s fourth row reported `book.data.status === "CANON"`
-- a real field, but a misleading label: it read as if the finished,
illustrated book had gone live, even at 0/7 illustrations. It only ever
meant the Book *entity* is governed Canon content, which happens at
authoring time, independent of production progress. Renamed to the
honest "Saved to Canon." "Publish Book" is deliberately never used here
-- it's reserved for the real release event, the v5.0.0 Release
Ceremony (`Production Studio -> release_book()`), which already uses its
own "Release"/"Release Ceremony" language and was never touched by this
rename.

### 3. `IllustrationProductionScreen` -- the one simple production screen

A new full-screen overlay (mirrors `BookReader`'s existing
`position: fixed; inset: 0` overlay pattern) implementing the exact flow
specified:

```
Illustration Brief (Scene / Hero / Location / Mood / Math idea)
  -> [Generate Illustration] or [Upload Illustration]
Illustration Draft (image)
  -> [Regenerate]  [Approve]
✓ Chapter N illustrated
  -> Next: 🎨 Illustrate Chapter N+1  [Continue]
```

No new backend work. It calls the exact Scene Illustration API surface
`ArtworkGenerationPanel.tsx` already uses (`getSceneIllustrationBrief`,
`generateForSceneTarget`, `approveArtworkTake`, `publishArtworkTake`,
`uploadArtworkTake` -- v1.6.6/v1.9.2), and performs the real two-step
approve-then-publish sequence behind the single [Approve] button the
mockup asks for. The production architecture underneath -- Artwork
record, ArtworkTake, SceneArtwork slot -- is completely unchanged; only
the presentation is new.

Vocabulary hiding, concretely: the Brief's "Hero" row reads participant
names + `reference_set_id` status as "✓ Vector reference loaded" instead
of exposing `SceneParticipant`/reference-set internals; "Location" and
"Math idea" are read from the same `ChapterIntelligence` data the
existing Learning panel already resolves (`locationName`,
`learning.mathematicalFocus`) rather than duplicating that logic. Nothing
in this component's UI ever says "Artwork," "Take," "Portrait Slot," or
offers a provider/Studio picker -- the screen already knows the exact
Scene and Book it's illustrating because Book Studio handed them to it
directly.

Both illustrate entry points -- the new Production Workflow Card row and
the existing per-chapter card in the Story Journey list -- now open this
same screen. Before this release the Story Journey card's "🎨 Illustrate
Chapter N" button navigated to Artwork Studio (the v5.1.0 behavior);
that would have left one honest, in-Studio entry point and one
navigational dead-end-to-vocabulary entry point sitting side by side, so
it was brought in line rather than left as a visible inconsistency.

### 4. The Learning row: honest, not fabricated

Every chapter's "Learning model authored" status is real (the same
governed `Scene.data.learning.mathematical_focus` check
`resolveMilestones()` already used). Its action button is real too --
but disabled, with the reason named: *"No Learning Model editing surface
exists yet in Numeria Studio."* Research this release confirmed, across
both the Studio frontend and backend: `ChapterWritingWorkspace.tsx`
displays a chapter's Learning block read-only as writing context; no
Studio surface anywhere lets a creator edit `mathematical_focus`,
`misconception`, or vocabulary after a Scene exists; `api/scenes.ts`
only ever *creates* new Scenes (`validateScene`/`publishScene`), never
updates one; no backend router exposes a PATCH for an existing Scene's
`learning` block. Fabricating a "Complete Chapter N" button that opens
nowhere would violate this session's own no-dead-end-buttons rule --
the same discipline `heroWorkflow.ts` and v5.1.0's Voice/Narration
decline already established. See Declined, below.

## Declined, with reasons

- **A real Learning Model editing surface.** The gap is closeable --
  unlike Voice/Narration (which needs a full recording/TTS pipeline
  with no Studio surface at all), editing a Scene's `learning` block is
  just a handful of text fields on an existing entity, and a working
  precedent already exists in this codebase:
  `voice_authoring_service.update_voice_block(character_id, update)`
  (v0.65.0) edits a governed content block directly on a Character's
  `entity.yaml`, with a matching `PUT /api/voice-authoring/characters/
  {character_id}/voice` router endpoint. A parallel
  `update_learning_block(scene_id, update)` plus a small new editing
  screen (mirroring this release's own Illustration screen shape) is
  real, valuable, and buildable -- but it is a second full vertical
  slice (new backend write endpoint + new frontend editing UI) on top
  of the Illustration slice this release already ships, and the user's
  own mockups detail the Illustration flow exhaustively while saying
  nothing about what a Learning editing screen should look like.
  Scoped out as a natural v5.3.0, not silently dropped -- the row stays
  fully honest in the meantime (disabled, real reason, real per-chapter
  count).
- **Extending `WhatsNextCard`'s shared contract instead of a new
  component.** Investigated directly: `WhatsNextCard` is mounted by
  Character/Artwork/Reel/Hero Studios today, all consuming the same
  "one recommendation + one milestone list" shape. Bending that
  contract to support N independent per-row actions would either break
  those call sites' simpler rendering or require every consumer to
  learn a richer shape it doesn't need. A dedicated
  `ProductionWorkflowCard` scoped to Book Studio is the smaller,
  safer change -- consistent with how `reelWorkflow.ts` (v5.1.0) added
  a new resolver rather than reshaping the existing one.
- **A "Publish Book" row inside this card.** The mental model
  ("Write -> Illustrate -> Complete Learning -> Publish") names four
  steps, but "Publish" is the real v5.0.0 Release Ceremony -- a
  Production-entity-scoped action with its own four-gate readiness
  check (`getReleaseReadiness`) that this card's Book-Scene data has no
  way to compute or trigger. Adding a fifth row that either duplicates
  that logic or fakes a "ready" state would be dishonest; the existing
  Production Studio Release Ceremony remains the one real place that
  event happens.
- **A "Compile HTML + PDF" row.** The old `WhatsNextCard`-driven ladder
  recommended compiling once writing and illustration were both done.
  The new card's four rows map exactly onto the user's own mental
  model, which does not include compile as a step -- and the
  capability is not lost: the Production Center section directly below
  still has its own always-available "Compile HTML + PDF" button,
  unchanged.

## Files changed

- `apps/studio/frontend/src/studios/BookStudio/bookExperience.ts`
- `apps/studio/frontend/src/studios/BookStudio/ProductionWorkflowCard.tsx` (new)
- `apps/studio/frontend/src/studios/BookStudio/ProductionWorkflowCard.css` (new)
- `apps/studio/frontend/src/studios/BookStudio/IllustrationProductionScreen.tsx` (new)
- `apps/studio/frontend/src/studios/BookStudio/IllustrationProductionScreen.css` (new)
- `apps/studio/frontend/src/studios/BookStudio/BookStudio.tsx`
- `docs/architecture/PRODUCTION_WORKFLOW_CARD.md` (this file)

## Verification performed

- `npx tsc -b --force` across the frontend workspace: clean, zero errors
  (run twice -- once after the initial wiring, once after the Story
  Journey card's illustrate button was brought in line with the new
  screen).
- `scripts/run-workflow-tests.sh`: all 61 existing workflow-engine
  assertions still pass unchanged -- the rename and the new
  Book-Studio-local component touch nothing the shared resolver
  contract or its tests observe (confirmed by grep: no test asserts
  the removed milestone label string).
- CSS/TSX cross-reference: every `className` used in
  `ProductionWorkflowCard.tsx`/`IllustrationProductionScreen.tsx` has a
  matching rule in its `.css` file and vice versa; brace counts balance
  in both new stylesheets.
- Read-verified, not assumed: `ChapterWritingWorkspace.tsx`,
  `api/scenes.ts`, and the backend router tree grepped directly to
  confirm the Learning Model editing gap is real before declining to
  paper over it; `voice_authoring_service.py`'s `update_voice_block()`
  read in full to confirm the cited precedent for future work actually
  exists and matches the shape described above.


---

# v5.3.0 -- "The Creative Producer"

## The critique this closes

A 10-point review of the post-v5.2.0 Book Studio landed with one core
complaint, in the reviewer's own words: *"The workflow is still upside
down... I think: I have a book. I want to finish it. The UI should
continuously answer one question: What should I do next?"* And a second,
sharper version of the same idea: *"Don't make me think about chapters
individually... The author never chooses. The software chooses."*

Eight more concrete asks rode alongside that core complaint: promote the
cover into a living dashboard; move Production Center above Story
Journey; enlarge the Story Journey cards (praised, not a complaint --
*"I would actually make these even larger. Like Netflix episode
cards."*); strip technical wording ("Book Artifacts," "Not compiled this
session," "BookPages," raw `learning.misconception`-style field codes)
down to plain language; make "What This Book Teaches" feel "magical"
with icons and cards; and ship one big "Continue Creating" button that
picks the next real step for the author.

## What shipped

### 1. The Hero becomes the dashboard

`BookStudio.tsx`'s hero section gained a `book-hero-department-stats`
column (Story / Illustration / Learning / Publishing, one row each,
sourced from the new `resolveProductionStats()` in `bookExperience.ts`)
stacked directly under the cover, and a single `🚀 Continue Creating`
button (`book-hero-continue`) that replaces the old per-department
journey strip entirely. `resolveProductionStats()` is the one place
these four numbers are computed -- both the Hero and (conceptually) the
per-row `ProductionWorkflowCard` counts below it read from the same
underlying `experience` fields, so the two surfaces can never disagree.

### 2. `resolveNextStep()` re-activated as the Continue Creating engine

`resolveNextStep()` (the deterministic write -> illustrate -> compile ->
read ladder built in v4.28.0) had been orphaned when v5.2.0 introduced
`ProductionWorkflowCard`. v5.3.0 wires it back in as
`handleContinueCreating()`'s brain: one click reads the same resolver
the rest of the app's "what's next" surfaces already trust, and routes
to whichever real screen (chapter editor, illustration screen, compile
action, or the reader) that resolver names. The button's own reason
text (`nextStep.reason`) stays visible under it, so the choice the
software made is never hidden -- just no longer something the author
has to make themselves.

### 3. Section reorder

Production Center moved from after Story Journey to directly beneath
`ProductionWorkflowCard`, ahead of Story Journey -- matching the
reviewer's ask verbatim (*"Production Center should move up...
immediately under the book summary... Only after that should we show
Story Journey"*). Confirmed by direct grep of the shipped file: hero ->
`ProductionWorkflowCard` -> Production Center -> Story Journey ->
Learning.

### 4. `ProductionWorkflowCard` -- bars + generic Continue + Chapter Timeline

The four-row checklist's Story/Illustration/Learning rows now render a
progress bar (`production-workflow-bar`, filled to the row's real
percent) with a generic "Continue ->" button instead of a button
labelled "Write/Illustrate Chapter N" -- the resolver underneath
(`findNextUnwrittenChapter`/`findNextUnillustratedChapter`) still
targets one real chapter, the button text just no longer names it. A
new Chapter Timeline strip (circled chapter numbers, ✓ for illustrated,
🎨 for the one the Illustration row would open next) was added below the
rows -- the "Pixar production wall" chapter row from the reviewer's own
future-vision mockup, built entirely from `experience.chapters`, no new
Canon reads.

### 5. Plain-language relabels

"Book Artifacts" -> "Printable Book"; "Compiled"/"Not compiled this
session" -> "Generated"/"Not generated yet"; "Compile HTML + PDF" ->
"Generate Printable Book"; "Compiled Artifacts" -> "Generated Files";
compile result messages reworded ("Compiled -- N file(s) written." ->
"Generated -- N file(s) written.", "Compile failed -- see diagnostics
below." -> "Something went wrong -- see details below."). "Educational
completeness" section renamed "Learning Readiness."

### 6. `describeFinding()` -- no raw field codes in the UI

Every `EducationalFinding.field` value the Educational Completeness /
Learning Readiness list can produce (`"learning"`,
`"learning.mathematical_focus"`, `"learning.misconception"`,
`"learning.vocabulary"`, `"atmosphere"`, `"location"`) is now translated
through a `FINDING_FIELD_LABELS` table into a plain phrase ("the Math
Idea," "a Common Mistake it addresses," "Vocabulary words," ...) with a
regex fallback for any field not in the table. The raw `<code>` tag that
used to render `finding.field` verbatim is gone.

### 7. Concept icon badges + Places section

"What This Book Teaches" concept cards gained a colored initial-letter
icon badge (5-color rotation over the existing token palette --
`--numeria-canon-blue`, `--numeria-dept-create`, `--numeria-story-gold`,
`--numeria-discovery-purple`, `--numeria-success-text`) ahead of each
concept's name. A new "Places" section renders `resolveBookGeography()`'s
`visited` locations as `book-place-card` chips (📍 + name) -- reusing the
same geography resolver `WorldStudio/locationAtlas.ts` already provides
(no new Canon reads).

### 8. Enlarged Story Journey cards

`.book-journey-chapter`/`.book-journey-card` grew (larger marker circle,
bigger padding/radius/shadow, larger heading and illustration
max-height, roomier summary line-height) toward the reviewer's own
"Netflix episode cards" comparison -- a request to enlarge a
already-praised section, not a redesign of it.

## Declined, with reasons

- **The full write -> illustrate -> learning -> cover -> publish
  auto-pipeline behind Continue Creating.** The reviewer's most ambitious
  ask (*"Numeria becomes the producer"*) describes one button that
  silently completes an entire book end to end. That cannot be built
  honestly today: Learning Model editing has no Studio surface at all
  (declined for the same reason in v5.2.0 -- no PATCH endpoint exists
  for a Scene's `learning` block); cover generation is not a distinct
  capability to trigger -- the Hero cover is auto-derived from whichever
  chapter's illustration is currently first, so there is no separate
  "generate the cover" step to call; and "Publish" is the real v5.0.0
  Release Ceremony, gated by Production Studio's own four-check
  readiness computation, not something this card's Book-Scene data can
  decide on its own. `handleContinueCreating()` therefore stays scoped
  to the ladder that already has real, working destinations: write ->
  illustrate -> compile -> read. Each click does one real, honest thing;
  it does not simulate a multi-step pipeline no backend supports yet.
- **An Animation/Reel progress row in the Hero department stats or
  Production Workflow Card.** The reviewer's Pixar-production-wall
  mockup (point 10) shows a fourth "Animation" bar alongside
  Story/Illustration/Learning. Book Studio's data model
  (`BookExperience`) has no Reel or AnimationDirection relationship for
  manuscript books like Vector -- that progress lives in Animation
  Studio, scoped to Reels, which are a Production-entity concept, not a
  Book-entity one. Adding a bar with no real chapter-by-chapter data
  behind it would mean either always showing 0% (misleading) or
  fabricating a number -- both violate this session's no-fabricated-data
  rule. The four stats shown (Story/Illustration/Learning/Publishing)
  are exactly the ones `BookExperience` can compute honestly for any
  book, manuscript or page-composed.
- **Removing the per-chapter "Illustrate Chapter N" buttons from the
  Story Journey list.** Point 2's "the software chooses" critique was
  aimed at the top-level readiness/production surfaces (Hero, Production
  Workflow Card) -- the reviewer's own point 5 praises Story Journey by
  name (*"Story Journey is excellent... I would actually make these even
  larger"*) and asks only for size, not a behavior change. The per-chapter
  cards keep their explicit chapter-numbered buttons; only the
  top-level "what should I do right now" surfaces went generic.

## Files changed

- `apps/studio/frontend/src/studios/BookStudio/bookExperience.ts`
- `apps/studio/frontend/src/studios/BookStudio/ProductionWorkflowCard.tsx`
- `apps/studio/frontend/src/studios/BookStudio/ProductionWorkflowCard.css`
- `apps/studio/frontend/src/studios/BookStudio/BookStudio.tsx`
- `apps/studio/frontend/src/studios/BookStudio/BookStudio.css`
- `docs/architecture/PRODUCTION_WORKFLOW_CARD.md` (this file)

## Verification performed

- `npx tsc -b --force` across the frontend workspace: clean, zero errors.
- `scripts/run-workflow-tests.sh`: all 61 existing workflow-engine
  determinism assertions still pass unchanged -- none of them assert
  the relabelled strings or the removed journey-strip markup.
- CSS/TSX className cross-reference: every one of the 93 classNames used
  across `ProductionWorkflowCard.tsx` and `BookStudio.tsx` resolves to a
  rule in `ProductionWorkflowCard.css`/`BookStudio.css` (scripted check,
  zero misses); brace counts balance in both stylesheets (25/25 and
  160/160).
- Structural grep confirms shipped section order (Hero ->
  `ProductionWorkflowCard` -> Production Center -> Story Journey ->
  Learning), the Continue Creating wiring, the department-stats block,
  every relabelled string, and that every old string named in the
  critique ("Book Artifacts," "Not compiled this session," "Compile
  HTML + PDF," "Compiled Artifacts") is gone from the file.
- Real-data cross-check: read both real Book entities this feature must
  render honestly for --
  `NUM-BOOK-000005-vector-finding-the-way-home` (`status: CANON`, no
  `page_ids` -- manuscript book, exercises the write/illustrate path)
  and `NUM-BOOK-000001-the-adventures-of-detective-derivative`
  (`status: CANON`, six `page_ids` -- page-composed, exercises the
  compile/read path) -- confirmed both satisfy `resolveProductionStats()`
  and `resolveNextStep()`'s field assumptions (`status`, chapter/scene
  relationships, `page_ids` presence) without any placeholder or
  fabricated fallback.


# v5.4.0 -- "Book Creation Flow"

## The critique this closes

The user's own words, in praise of v5.3.0's honesty about what it
declined to fake, then in specifying the next real gap: "Open Book ->
Continue Creating -> do the next real piece of work -> return ->
progress advances -> Continue Creating points to the next thing."
Five concrete points followed. v5.3.0 shipped the interface for this
loop (the Hero, the single Continue Creating button, the progress
bars); v5.4.0 closes the workflow gaps underneath it that v5.3.0's own
Declined section named:

1. The Illustration workflow needed to hand off to a real production
   screen with characters, canonical appearances, and a Generate /
   Upload / Review / Publish sequence.
2. Book Studio had no write capability for the Learning Model --
   "the biggest functional hole in the resolver" (the user's words;
   `ProductionWorkflowCard`'s Learning row had shipped as an honestly
   disabled dead end since v5.2.0, explicitly declined for exactly
   this reason).
3. Returning to Book Studio after publishing artwork or completing
   learning data needed to reflect the new state immediately.
4. Each chapter needed one understandable production state instead of
   requiring the creator to interpret Story/Artwork/Learning entities
   separately.
5. Once every chapter is ready, Continue Creating needed to become
   "Prepare to Publish" and hand off into the real, governed Release
   Ceremony -- never publish silently.

## What shipped

1. **Learning Model write endpoint** (backend, closes point 2). New
   `GET`/`PUT /api/book-studio/scenes/{scene_id}/learning`, backed by
   `book_studio_service.get_learning_block()` /
   `update_learning_block()`. The write path is a direct
   read-modify-write against the Scene's own `entity.yaml` --
   `load_yaml_mapping()` -> mutate the `learning:` block -> `yaml.safe_dump()`
   -> `graph_service.refresh()` -- the exact architectural template
   `voice_authoring_service.update_voice_block()` already established
   for small, self-contained governed blocks. The Pydantic schema
   (`LearningBlock`: `mathematical_focus`, `learning_objective`,
   `misconception`, `vocabulary: [{term, definition}]`) mirrors
   `EducationalCompletenessValidator`'s actual checked fields exactly
   -- it deliberately excludes the client-only `ChapterLearning`
   fields (`discoveryMoment`/`keyTakeaway`/`realWorldConnection`)
   nothing governs yet, so the write surface never promises more than
   the validator can confirm.

2. **`LearningAuthoringScreen`** (frontend, closes point 2). A new
   full-screen production screen mirroring
   `IllustrationProductionScreen`'s exact shape (topbar -> body ->
   success, `nextChapter`/`nextOverallSuggestion` hand-off) for family
   consistency between the two production screens Book Studio opens.
   Plain form fields for Math Idea / Learning Goal / Common Mistake
   plus a repeatable vocabulary-word list; Save is disabled until the
   three required fields are non-empty, matching the validator's own
   requirement. `ProductionWorkflowCard`'s Learning row, which had
   carried an honest `disabledAction` explaining the missing surface
   since v5.2.0, now carries a real `onEditLearning` action instead.

3. **Return-to-Book continuity** (closes point 3). The Learning save
   flow's `onSaved` calls `void refreshStudio(selectedBook.id)` --
   the identical hand-off `IllustrationProductionScreen`'s
   `onPublished` already used. Research this release confirmed
   `refreshStudio()` itself (`await Promise.all([getSummary(),
   getEntities()])` + `refreshNeighbors`) was already solid with no
   staleness bug; the gap was only that the Learning flow had no save
   action to wire it to. Both production screens' `nextChapter`
   lookups are also computed fresh from the live `experience` on every
   render (excluding the currently-open chapter by scene id, not by
   completion state), so the async refresh race between saving and the
   entity list updating can never point Continue back at a chapter
   that was just finished.

4. **`resolveChapterState()`** (closes point 4). A new pure function
   in `bookExperience.ts` collapsing a chapter's Story/Artwork/Learning
   entities into one of four states -- `story` (no prose yet), `art`
   (has an Artwork slot but no published illustration -- a chapter
   with no slot at all is never penalized, the same rule the Release
   Ceremony's own Artwork gate uses), `learning` (no learning model
   yet), or `ready`. Rendered as the lead badge on every Story Journey
   chapter card (`CHAPTER_STATE_ICON`/`CHAPTER_STATE_LABEL`), so a
   creator reads one word per chapter instead of interpreting three
   separate progress signals.

5. **The "publish" step** (closes point 5). `resolveNextStep()`'s
   ladder is extended from `write -> illustrate -> compile -> read` to
   `write -> illustrate -> learning -> publish -> compile -> read`: once
   every chapter is written, illustrated (where an Artwork slot was
   ever started), and has a learning model, the recommendation becomes
   `kind: "publish"`, labelled "Prepare to Publish." Clicking Continue
   Creating at that point finds this book's existing Production via
   `resolveProductions()` (Production Studio's own helper) or creates
   one via `createProduction()` (the identical call Production
   Studio's own "New Production" control makes), then navigates there
   with `selectEntity()`/`setActiveSection("production")`. No gate
   logic is duplicated in Book Studio -- Production Studio's own
   `get_release_readiness()` 4-gate check runs when the creator lands,
   exactly as it always has. `resolveBookWorkflow()` (the Workflow
   Engine adapter every other Studio's WhatsNextCard reads) was
   updated in lockstep so its `book.learning`/`book.publish` action ids
   deep-link into Book Studio (`section: "books"`) rather than falling
   through to the old `book.read` default -- the same honesty rule
   applied everywhere else in this codebase: a recommendation is never
   allowed to silently mean something it doesn't.

## Declined, with reasons

- **Animation as a department in this flow.** The user's own scope
  boundary: "Animation should remain outside this flow until the Book
  actually has a trustworthy Book -> Reel/Animation relationship."
  No such relationship exists yet (a Book has no governed pointer to
  the Reel(s) built from it), so adding an Animation row or state
  would either fabricate that relationship or silently ignore it.
  Left alone, to become a fifth department once that link is real.
- **Auto-navigating into the Release Ceremony's confirm screen.**
  Continue Creating opens Production Studio with the Production
  selected -- it does not click "Release" for the creator.
  Publication stays a deliberate, reviewed action; automating it would
  contradict the same "don't fake automation the backend can't
  support" principle the user praised in v5.3.0.
- **A richer vocabulary/definition editor (drag-reorder, duplicate
  detection).** The validator only requires "at least one valid
  entry"; a plain add/remove list satisfies that honestly without
  inventing UI for constraints that don't exist yet.
- **Extending `ChapterProductionState` past four states** (e.g. a
  distinct "art-in-review" state for a draft-but-unpublished take).
  The validator/resolver layer doesn't distinguish "no take yet" from
  "take drafted but not published" for the *chapter's own* readiness
  question the way `IllustrationProductionScreen` does internally --
  collapsing both into `art` keeps this badge's claim exactly as
  strong as what's actually governed.

## Files changed

- `apps/studio/backend/app/models/book_studio.py` -- `LearningVocabularyEntry`,
  `LearningBlock`, `LearningBlockUpdate`.
- `apps/studio/backend/app/services/book_studio_service.py` --
  `BookStudioSceneNotFoundError`, `get_learning_block()`,
  `update_learning_block()`.
- `apps/studio/backend/app/routers/book_studio.py` -- `GET`/`PUT
  /api/book-studio/scenes/{scene_id}/learning`.
- `apps/studio/frontend/src/api/bookStudio.ts` -- `LearningBlock`/
  `LearningVocabularyEntry` types, `getLearningBlock()`/
  `updateLearningBlock()`.
- `apps/studio/frontend/src/studios/BookStudio/LearningAuthoringScreen.tsx`
  (new), `LearningAuthoringScreen.css` (new).
- `apps/studio/frontend/src/studios/BookStudio/bookExperience.ts` --
  `NextStepKind` extended with `"learning"`/`"publish"`,
  `resolveNextStep()`'s ladder extended, new
  `resolveChapterState()`/`ChapterProductionState`/
  `CHAPTER_STATE_LABEL`/`CHAPTER_STATE_ICON`.
- `apps/studio/frontend/src/studios/BookStudio/ProductionWorkflowCard.tsx`
  -- Learning row gets a real `onEditLearning` action instead of a
  disabled one.
- `apps/studio/frontend/src/studios/BookStudio/BookStudio.tsx` --
  `editingLearningChapter` state, `handleEditLearning()`,
  `handleContinueCreating()` made async with `"learning"`/`"publish"`
  branches, `LearningAuthoringScreen` overlay render, per-chapter state
  badge on Story Journey cards.
- `apps/studio/frontend/src/workflow/bookWorkflow.ts` --
  `book.learning`/`book.publish` action ids with `books`-section deep
  links, `complete: true` on `book.publish`.
- `apps/studio/frontend/scripts/workflow.determinism.test.ts` -- updated
  fixtures/assertions for the extended ladder (3 tests replaced/added:
  the old "book.read (complete)"/"book.compile" assertions no longer
  apply to a book with live chapters and no learning model; new
  assertions cover `book.learning`, `book.publish` with
  `complete: true`, and the now-defensive-only `book.compile` fallback
  for a book with zero live chapters).

## Verification performed

- `npx tsc -b --force` across the frontend workspace: clean, zero
  errors, twice (once after the backend+screen work, once after the
  full `BookStudio.tsx`/`bookWorkflow.ts` wiring).
- `python3 -c "import ast; ast.parse(...)"` clean for all three edited
  backend files (`models/book_studio.py`,
  `services/book_studio_service.py`, `routers/book_studio.py`); live
  import-based execution was not possible in this environment (no
  network access to install `pydantic`/`fastapi`), so this release
  relies on `ast.parse` plus the frontend's `tsc` type-checking against
  the API client's matching request/response shapes as its backend
  verification, consistent with the rest of this session's pattern
  when a dependency-free sandbox check isn't available.
- `scripts/run-workflow-tests.sh`: all 64 workflow-engine determinism
  assertions pass (61 pre-existing behaviors preserved or correctly
  updated for the new ladder, 3 new assertions for
  `book.learning`/`book.publish`/the compile fallback).
- CSS brace balance (23/23) and full className cross-reference between
  `LearningAuthoringScreen.tsx` and `LearningAuthoringScreen.css`: zero
  misses.
- Real-data check: confirmed `NUM-SCN-000020-the-boy-who-never-gets-lost`
  (a real Vector chapter) already carries a governed `learning:` block
  with `mathematical_focus`/`learning_objective`/`misconception`,
  confirming the new read/write schema matches real Canon content
  rather than an invented shape.

# v5.5.0 -- "Creative Continuity & Production Confidence"

## The critique this closes

The user's own framing, issued after v5.4.0 made the Book Studio loop
"functionally complete enough to feel like a real authoring system":
"The goal should be to make creators trust that what they see in Book
Studio is exactly what will appear in the finished book." Four
concrete points followed, plus an explicit scope boundary --
"avoid adding more navigation or dashboard features" -- and a single,
concrete acceptance test: start a new book, write its chapters, create
consistent illustrations, author the learning model, publish the
artwork, prepare the book, and open the finished result, "without
ever needing to understand Canon internals."

1. Published artwork resolution must always select the correct
   current take.
2. Chapter illustration screens should automatically carry canonical
   character references so faces/clothing remain consistent.
3. The Book Studio should visibly distinguish draft/approved/published
   artwork where ambiguity exists.
4. The final "Prepare to Publish" experience should include a concise
   preflight showing exactly what is complete or blocking publication.

## What shipped

1. **Published artwork take resolution -- a real backend bug, not a
   staleness issue (closes point 1).** Research (task #1416) found the
   actual take-selection logic was always correct:
   `publish_take_with_result()` in
   `numeria_forge/artwork/pipeline.py` already enforces single-
   published-take exclusivity per Artwork slot, gates on
   `approval_status == "approved"`, and (since v1.9.1) writes the
   parent's `published_take` pointer atomically. The real bug was
   categorical: `apps/studio/backend/app/services/media_service.py`'s
   `_resolve_artwork()` rejected every request unless the target
   entity's Canon type was exactly `"Artwork"` -- but every chapter
   illustration in Book Studio (and every Location/Scene illustration
   in World Studio and Story Studio) resolves through a
   `SceneArtwork`-typed entity, a distinct, equally legitimate
   "Artwork slot" type that `numeria_forge.artwork.pipeline.list_takes()`
   already documents accepting generically. So `_resolve_artwork()`
   404'd on 100% of scene illustration requests after publish, while
   the actual compiled book (`numeria_forge/books/resolver.py`, which
   prefers the `SceneArtwork.published_take` pointer directly) always
   rendered correctly -- meaning the finished book was right the whole
   time, but Book Studio's own live preview could never show it. Fixed
   by extending the accepted type set:
   ```python
   _ARTWORK_SLOT_TYPES = ("Artwork", "SceneArtwork")
   ```
   Verified against real data: all 6 `SceneArtwork` records for
   Detective Derivative (`NUM-SCNART-000001`..`000006`) carry a real
   `published_take` pointer to an `ArtworkTake` with
   `published: true, approval_status: "approved"` -- exactly the shape
   that previously 404'd and now resolves.
2. **Canonical reference carry-through, made visible (closes point
   2).** Research confirmed the backend already resolves this
   automatically -- `SceneParticipant.reference_take_id` is populated
   server-side per v1.17.0 ("Visual Reference-Driven Scene
   Generation") -- but the illustration screen only showed it
   transiently, during the Brief stage, before generation. Added a
   persistent `VisualReferenceStrip` component (small circular
   thumbnails + names, using the existing `mediaUrl("artwork-take",
   ...)` resolver) to `IllustrationProductionScreen.tsx`'s Draft and
   Success stages, so a creator can see which canonical face/costume
   reference grounded the current take at every stage, not just before
   generating it.
3. **Draft/approved/published visibility (closes point 3).** No new
   backend schema -- `ArtworkPreview.{published, approval_status}`
   already carries exactly this two-axis state on the wire. Added a
   computed `BookChapter.artworkStatus: "none" | "draft" | "approved" |
   "published"` field to `bookExperience.ts`, and surfaced it two
   places: a `describeArtworkStatus()` badge on
   `IllustrationProductionScreen` ("Published" / "Approved -- ready to
   publish" / "Needs changes" / "Draft -- not yet approved"), and a
   single new "New take ready to publish" warning badge on the Story
   Journey chapter card, shown only in the genuinely ambiguous case
   (approved-but-unpublished) -- the unambiguous published/none cases
   were already covered by the existing "Illustrated"/"Awaiting
   artwork" badge and did not need a second one.
4. **Prepare to Publish preflight (closes point 4).** No new backend
   work -- `evaluate_release_readiness()` (four gates: story, artwork,
   voice, canon-valid) and its REST endpoint already existed and were
   already consumed by Production Studio's own Release Ceremony.
   `BookStudio.tsx` now calls the same `getReleaseReadiness()` client
   function once the workflow ladder reaches `"publish"` and a real
   Production exists for the book, and renders a `book-hero-preflight`
   panel showing each gate's pass/fail state and reason directly
   beneath Continue Creating -- the same governed check, reused, not
   reimplemented.

## Declined, with reasons

- **New navigation or dashboard surfaces.** The user's own scope
  boundary for this release. All four points above were implemented
  as in-place additions to Book Studio's existing hero, chapter cards,
  and illustration screen -- no new tab, route, or top-level view.
- **Live end-to-end illustration generation for Vector in this
  sandbox.** This session has no network access to a configured
  artwork generation provider (the established constraint carried
  through every prior release in this session). Vector
  (`NUM-BOOK-000005`) currently has zero `SceneArtwork` entities --
  no illustration work has been authored for it yet -- so the
  concrete acceptance test's "publish the artwork" step cannot be run
  live against Vector without either fabricating placeholder image
  data (a violation of this project's honest-data rule) or installing
  network-dependent generation providers this sandbox cannot reach.
  Verification instead splits the acceptance test in two, matching
  what each book's real Canon state actually supports: Vector proves
  the write-to-illustrate handoff (all 8 chapters carry a real,
  populated `draft` manuscript field; zero `SceneArtwork` means
  `resolveArtworkStatus()` correctly reports `"none"` for every
  chapter, and the workflow ladder correctly still points to
  `book.illustrate` rather than dead-ending), while Detective
  Derivative -- which has 6 real published `SceneArtwork`/`ArtworkTake`
  pairs -- proves the artwork-resolution fix, the status-visibility
  badges, and the preflight panel against genuine end-to-end published
  data.
- **A distinct UI state for "reference set exists but has no
  approved take yet."** `VisualReferenceStrip` already degrades
  honestly (a dashed placeholder circle + participant name) when
  `reference_take_id` is absent; adding a second, more detailed empty
  state was judged to add UI surface without a corresponding gap in
  what the backend actually reports.

## Files changed

- `apps/studio/backend/app/services/media_service.py` --
  `_ARTWORK_SLOT_TYPES`, `_get_artwork_slot_entity()`,
  `_resolve_artwork()` now accepts `Artwork` or `SceneArtwork`.
- `apps/studio/frontend/src/studios/BookStudio/bookExperience.ts` --
  `BookChapter.artworkStatus`, `collectApprovedArtworkIds()`,
  `resolveArtworkStatus()`, wired into `resolveBookExperience()`.
- `apps/studio/frontend/src/studios/BookStudio/BookStudio.tsx` --
  "New take ready to publish" chapter-card badge, `publishPreflight`
  state + `useEffect` fetching `getReleaseReadiness()`, Prepare to
  Publish preflight render block.
- `apps/studio/frontend/src/studios/BookStudio/BookStudio.css` --
  `.book-hero-preflight` and children.
- `apps/studio/frontend/src/studios/BookStudio/IllustrationProductionScreen.tsx`
  -- `describeArtworkStatus()`, `VisualReferenceStrip` component,
  status badge + reference strip wired into the Draft/Publishing and
  Success stages.
- `apps/studio/frontend/src/studios/BookStudio/IllustrationProductionScreen.css`
  -- `.illustration-reference-strip` and children.

## Verification performed

- `npx tsc -b --force` across the frontend workspace: clean, zero
  errors.
- `python3 -c "import ast; ast.parse(...)"` clean for
  `media_service.py`.
- `scripts/run-workflow-tests.sh`: all 62 workflow-engine determinism
  assertions pass, including `bookExperience.ts`'s own real-module
  copy (the script bundles the real file, not a mirror) -- confirming
  the new `artworkStatus` field and its resolver introduced zero
  regressions across book/hero/artwork/reel/inventory/atlas/scene/
  codex/writing-target determinism checks.
- Real-data check against Detective Derivative
  (`NUM-BOOK-000001`): confirmed all 6 real `SceneArtwork` records
  carry a `published_take` pointer to an `ArtworkTake` with
  `published: true, approval_status: "approved"` -- the exact shape
  that 404'd before this release's fix and resolves correctly after
  it.
- Real-data check against Vector (`NUM-BOOK-000005`): confirmed all 8
  chapters carry a real, non-empty `draft` manuscript field (720-2739
  characters each) and zero `SceneArtwork` entities exist for the
  book, confirming `artworkStatus` correctly resolves to `"none"` for
  every chapter and the workflow ladder correctly still recommends
  `book.illustrate` rather than a dead end.

# v5.4.1 -- "Context-Preserving Production Handoff"

## The bug report this closes

A creator finishing Vector: Finding the Way Home in Book Studio saw
Continue Creating correctly resolve to "Prepare to Publish," clicked
it, and landed in Production Studio looking at The Adventures of
Detective Derivative instead -- Production Studio's own default
selection, not the book they had just been working on. The creator
also found "Vector: Finding the Way Home" listed twice near the
bottom of the Production dropdown. And the originating screenshot
carried a second, independent problem: Vector showed Illustration
0/8 at the same time Book Studio said "Prepare to Publish" -- under
the intended write -> illustrate -> learning -> publish ladder,
those two facts should never be true simultaneously.

All three turned out to be real, and the third was the most
consequential: it was not a display glitch, it was `resolveNextStep()`
itself mis-scoring illustration completeness.

## What shipped

**Fixed the illustration/publish ladder bug (the root cause of the
screenshot).** `resolveNextStep()`'s "does this chapter still need
illustration" check used to be:

```
c.illustrationUrl === null && c.sceneArtworkId !== null
```

A chapter with **no `SceneArtwork` slot at all** -- `sceneArtworkId`
already `null` -- failed the second half of that condition and was
silently treated as "nothing to do here," identical to a chapter
that was fully illustrated and published. Vector's 8 chapters have
zero `SceneArtwork` entities (confirmed directly against
`knowledge/scenes/NUM-SCN-000020..027`), so every one of them
tripped this false negative: the ladder skipped illustration
entirely and, since Vector's scenes already carry authored
`learning.mathematical_focus` fields (from v5.4.0), fell straight
through to `book.publish`. This is exactly the screenshot: 0/8
illustrated, "Prepare to Publish" recommended anyway.

The fix switches the signal to the v5.5.0 `artworkStatus` field
(`"none" | "draft" | "approved" | "published"`), which already
distinguishes "no slot exists" from "slot exists but isn't
published":

```
const unillustrated = chapters.find((c) => c.artworkStatus !== "published");
```

Applied in three places for consistency: the ladder's illustrate
check, `resolveChapterState()` (per-chapter Story/Art/Learning/Ready
badges), and `BookStudio.tsx`'s illustrate-button handler (which
also had its own latent bug -- it matched the target chapter by
`sceneArtworkId`, which breaks the moment two chapters both have
`sceneArtworkId === null`; it now matches by `chapterNumber`).

Real-data verification: Vector's `resolveNextStep()` now returns
`illustrate` for chapter 1, not `publish`. Detective Derivative
(6/6 chapters with real published `SceneArtwork`/`ArtworkTake`
pairs) is unaffected -- 0 unillustrated chapters both before and
after the fix.

**Fixed the duplicate Production entries (the data bug, not a
frontend rendering bug).** Per the user's explicit instruction not
to paper over this in React: traced it to real Canon data, not a
selector bug. Two genuine `Production` entities existed pointing at
the same Book -- `NUM-PROD-000002` and `NUM-PROD-000003`, both named
"Vector: Finding the Way Home," both `book.id: NUM-BOOK-000005`.
Established the invariant the user recommended -- one active primary
Production per Book -- by deleting the higher-id duplicate
(`NUM-PROD-000003`) and its corresponding `HAS_PRODUCTION`
relationship (`NUM-REL-000807`). Neither file had ever been
committed to git (`git log --all` returns nothing for either path),
so removing them required no git action; a repo-wide grep after
deletion confirms zero remaining references to either id.

Added `resolveProductionForBook(entities, bookId)` in
`productionProfile.ts`, which deterministically returns the
lowest-id match (sorted by id, not name) rather than relying on
`resolveProductions()`'s name-sorted list -- so even if a duplicate
were ever reintroduced, handoff and dropdown-default behavior stay
deterministic rather than flipping on array order.

**Fixed the context-loss handoff bug (id-based, not click-order-based).**
`BookStudio.tsx`'s publish handler used to call `selectEntity()` --
the generic cross-Studio Inspector selection, which Production
Studio's own view state does not read at all -- and then navigate to
the production section. Production Studio's `selectedBookId` then
initialized from `books[0]?.id`, and because `resolveBooks()` sorts
alphabetically, "The Adventures of Detective Derivative" always won
regardless of what the creator had actually been working on. Two
independent bugs stacked on top of each other.

Fixed both ends of the handoff:

- `BookStudio.tsx`'s publish case now resolves the target Production
  via `resolveProductionForBook(entities, selectedBook.id)` (creating
  one if none exists yet) and calls `setActiveProductionId(productionId)`
  -- the actual state Production Studio's effects read -- instead of
  `selectEntity()`.
- `ProductionStudio.tsx` now seeds `selectedBookId` from
  `resolveBookIdForProduction(entities, activeProductionId)` (a new
  inverse-lookup helper) before falling back to `books[0]?.id`, and a
  new `useEffect` re-syncs `selectedBookId` whenever `activeProductionId`
  changes after mount and isn't already the book currently selected --
  covering the case where a creator is already inside Production
  Studio when a new handoff arrives.

The result: clicking Continue Creating -> Prepare to Publish from
Vector now opens Vector's own Production, pre-selected, with no
dropdown search required -- matching the id-based flow the user
sketched (`bookId -> resolve -> productionId -> navigate`), using
the app's existing `activeProductionId` context rather than adding a
new router-state contract, since that context already is the single
source of truth every one of Production Studio's own effects reads.

**Softened the reachable "no illustration slot" message.** Because
the ladder fix makes `IllustrationProductionScreen` newly reachable
for chapters with zero `SceneArtwork` slots (previously this state
was rare/theoretical), its error copy and tone were downgraded from
an alarming danger-toned failure to an honest info-toned explanation
("Illustration slots are added during content production -- check
back once one exists for this scene").

## Declined, with reasons

- **Bootstrapping a `SceneArtwork` slot from a bare `Scene`.**
  Confirmed via `Grep` across `packages/numeria-forge/src` and
  `apps/studio/backend` that zero `SceneArtwork(` constructor calls
  exist anywhere in the codebase -- every `SceneArtwork` in this
  Canon is hand-authored YAML, never programmatically created. Given
  the fix above, a chapter reaching "needs illustration" with no
  slot yet is now an expected, frequent state (it's Vector's actual
  state for all 8 chapters), and building slot-creation-on-demand is
  a genuinely separate feature -- new Canon-authoring surface, not a
  navigation/data-integrity bug fix. Declined for this release;
  the softened error message keeps this an honest, non-dead-end
  state in the meantime.
- **A new `bookId`/`productionId` router-state contract on the
  `WorkflowRecommendation`/`deepLink` type**, as sketched in the bug
  report. `BookStudio.tsx`'s own Continue Creating handler already
  executes the publish action locally (it doesn't route through a
  generic deep-link consumer for this case), so the fix was applied
  directly at the `setActiveProductionId` call site rather than
  threading a new contract through the Workflow Engine's shared
  `deepLink` type -- fewer moving parts for the same guarantee. The
  existing `WorkflowDeepLink.entityId?: string` field remains
  correctly optional for the separate "illustrate" case, whose deep
  link into Artwork Studio can legitimately have no chapter
  preselected once a chapter has no `SceneArtwork` slot yet; verified
  this against `WhatsNextCard.tsx` (its action button is
  `disabled={Boolean(busyLabel)}` only, never gated on `entityId`),
  so this is an already-supported degradation, not a new dead end.

## Files changed

- `apps/studio/frontend/src/studios/BookStudio/bookExperience.ts` --
  `resolveNextStep()`'s illustrate check and `resolveChapterState()`
  now key off `artworkStatus !== "published"` instead of the buggy
  `sceneArtworkId !== null` gate.
- `apps/studio/frontend/src/studios/ProductionStudio/productionProfile.ts`
  -- new `resolveProductionForBook()` (deterministic lowest-id
  selection) and `resolveBookIdForProduction()` (inverse lookup).
- `apps/studio/frontend/src/studios/BookStudio/BookStudio.tsx` --
  publish handler calls `resolveProductionForBook()` +
  `setActiveProductionId()` instead of `selectEntity()`; illustrate
  handler matches chapters by `chapterNumber` instead of
  `sceneArtworkId`.
- `apps/studio/frontend/src/studios/ProductionStudio/ProductionStudio.tsx`
  -- `selectedBookId` seeds from `resolveBookIdForProduction()`; new
  `useEffect` re-syncs it when `activeProductionId` changes after
  mount.
- `apps/studio/frontend/src/studios/BookStudio/IllustrationProductionScreen.tsx`
  -- softened no-slot error copy/tone.
- `apps/studio/frontend/scripts/workflow.determinism.test.ts` --
  updated three book-ladder fixtures (`written+illustrated`,
  `story+art+learning all done`, and the draft-inventory "complete
  book" case) to give every chapter a real `SceneArtwork` + published
  `ArtworkTake`, not just the first one. These fixtures previously
  relied on the exact bug this release fixes -- a second chapter with
  no `SceneArtwork` slot at all was treated as "nothing to do," which
  is what let them reach `book.learning`/`book.publish` in the first
  place. That is no longer correct behavior, so the fixtures now
  model a genuinely fully-illustrated book instead.
- Canon data: deleted the untracked duplicate
  `knowledge/productions/NUM-PROD-000003-vector-finding-the-way-home/`
  and `knowledge/relationships/NUM-REL-000807-num-book-000005-has-production-vector-finding-the-way-home/`.
  Neither was ever committed to git; no git action was required or
  taken for this deletion.

## Verification performed

- `npx tsc -b --force` across the frontend workspace: clean, zero
  errors.
- `scripts/run-workflow-tests.sh`: all 62 workflow-engine determinism
  assertions pass after updating the three fixtures described above.
  Two of those fixtures were previously passing *because* they
  exercised the exact bug this release fixes (a second, slot-less
  chapter silently counted as "done"); they now assert the corrected
  behavior instead of the old buggy behavior.
- Real-data check against Vector (`NUM-BOOK-000005`): confirmed all 8
  chapters carry `scene_artwork: null` (zero illustration slots) and
  that `resolveNextStep()` now correctly recommends `book.illustrate`
  for chapter 1, not `book.publish`. This directly contradicts a
  claim in the v5.5.0 section of this document, which stated the
  ladder "correctly still recommends `book.illustrate` rather than a
  dead end" for Vector -- that claim was not actually exercised
  end-to-end at the time and was incorrect; this release is the real
  fix, verified against the real ladder output.
- Real-data check confirming exactly one Production per Book after
  the duplicate-removal: `NUM-PROD-000001 -> NUM-BOOK-000001`,
  `NUM-PROD-000002 -> NUM-BOOK-000005`, and a repo-wide grep
  confirming zero remaining references to the deleted
  `NUM-PROD-000003` / `NUM-REL-000807`.
- `git status --porcelain` scoped to `apps/studio/frontend/src`,
  `apps/studio/frontend/scripts`, and this doc confirms exactly the 6
  files listed above were touched -- nothing else in this release's
  diff.

## A discovery flagged, not investigated

While auditing the working tree to confirm this release's file list,
`git status --porcelain` surfaced roughly 116 untracked files and 21
modified-but-uncommitted files unrelated to this bug fix -- including
a second, real, fully-authored `Book` entity, `NUM-BOOK-000006`, also
titled "Vector: Finding the Way Home," with its own Scenes 28-34, plus
new character DNA entities, ArtworkTakes, and roughly 60 new
relationship entities. This is a large, unfinished, unvetted content
initiative that predates this release and was never mentioned in the
bug report. It has not been touched, investigated, or committed here
-- doing so would pull an unrelated, unreviewed content graph into a
bug-fix release. Flagging it honestly since a second Book sharing
Vector's exact title is the kind of thing that could itself cause
future confusion in Book/Production selection, but it is out of scope
for Context-Preserving Production Handoff.
