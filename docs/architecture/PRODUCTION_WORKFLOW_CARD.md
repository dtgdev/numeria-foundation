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
