# The Living Story Canvas (v3.9.2)

## Vision

v3.9.1 gave a hero's Stories tab a one-click bridge into Story Forge.
Once you arrived, though, "Story Forge" was still `SceneCreatorDialog`
-- a modal with labelled fields, a Live Preview card, and a Publish
button. The PRD's ask: replace that software-feeling dialog with a
guided story-authoring journey -- the hero personally invites the
author in, a book cinematically opens, and writing happens inside a
two-page manuscript rather than a form -- while every real system
underneath (Canon validation, publishing, the Book/Scene model, the AI
provider) keeps working exactly as it did before.

## What shipped, task by task

**Task 1 -- Hero Story Invitation.** A new `HeroStoryInvitation`
component is the first thing the author sees, replacing the old
dialog's "Forge a Story Scene" title outright. It shows the hero's
real portrait, plays their real published voice greeting when one
exists (`resolvePrimaryVoiceLine`'s exact rule, re-resolved from the
globally-loaded entity list rather than a per-hero neighbor fetch --
see "Technical notes" below), and displays their real
`signature_quote`. Underneath, a fixed four-line invitation script
("Welcome back... Will you help me write what happens next?") --
honestly generic prose, not fabricated per-hero dialogue, consistent
with `heroNarrative.ts`'s own "one voice per domain, not per hero"
precedent from v3.9.0. Below that: real Book title (or "A new
adventure" if this hero isn't a primary character on any Book yet),
hero name, a computed "Current Chapter" (existing Scene count in that
Book, plus one), and a real Learning Goal (the Book's own
`educational_concepts`, via the unmodified `readStorybookCoverMeta()`
from v3.9.0). No authoring controls are visible at this stage. A
single "Begin Writing" button proceeds.

**Task 2 -- Living Book Opening.** `LivingBookOpening` plays a ~2.4s
cinematic (cover appears, camera zoom, cover swings open via a
`rotateY` transform, pages reveal, fade to the writing Canvas) --
2D CSS transforms standing in for a true 3D open, the same honest
substitute `BookTransition.tsx` (v3.9.0) already established for its
own book-opening beat. `prefers-reduced-motion` collapses it to a
single ~200ms fade.

**Task 3 -- Living Story Canvas (replaces the modal).**
`LivingStoryCanvas.tsx` is a full-screen `position: fixed` overlay,
not a `<Dialog>` -- there is no modal chrome, no title bar with a
Close X, just the manuscript. A two-page book layout: the left page
shows the hero (portrait, quote), a real Story recap (the target
Book's own `summary` field, or "This is the beginning of a new story"
for a new one), the Chapter/Learning Goal context strip, and the new
Story Continuity Panel (Task 6). The right page holds the chapter
title, the manuscript text area, a compact "Cast & Concepts" strip
(the same `participants`/`concepts` fields the real `SceneDraft`
schema requires, kept but visually minimized rather than removed --
see "Declined, with reasons"), an illustration placeholder, the Living
Chapter Preview (Task 5), the Story Companion (Task 4), and the
Validate/Publish actions with the same diagnostics list the old dialog
used.

**Task 4 -- Story Companion.** `StoryCompanion.tsx` calls the exact
same backend the old `AiDraftPanel` did (`generateAiDraft`/
`getAiStatus`, `entity_type: "Scene"`) -- Task 9 asks for the AI
provider abstraction to be reused without modification, so this is a
re-skin, not a new pipeline. Collapsed by default behind a "✨ Story
Companion" toggle, and adds the PRD's own seven example prompts as
one-click chips (Continue the dialogue / Suggest the next scene / Make
this funnier / Explain the math naturally / Increase suspense / Make
it suitable for Grade 4 / Rewrite for college students) alongside the
existing free-text brief.

**Task 5 -- Living Chapter Preview.** `LivingChapterPreview.tsx`
shows "A Blank Chapter Awaits" until either the title or text has
real content, then switches to a live view: chapter title, hero
portrait, the manuscript's own opening text (never a fabricated
excerpt), and an honestly-computed reading-time estimate (same
"real data, computed, honestly labeled" convention
`readStorybookCoverMeta()`'s own reading-time field already
established in v3.9.0).

**Task 6 -- Story Continuity Panel.** `StoryContinuityPanel.tsx` is a
read-only `<dl>` -- Current Hero, Current Book, Mathematical Topic
(the Book's `educational_concepts`), Current Relationships (the
hero's own authored `relationships:` bonds, via the unmodified
`getCharacterBonds()`), Current Location (the Book's
`primary_location`, via the unmodified `getBookLocations()`), and
Current Lesson. Every value is resolved once by `LivingStoryCanvas`
from real Canon fields and passed down as plain strings -- the panel
itself does no fetching.

**Task 7 -- Immersive writing environment.** All CSS, all subtle: a
faint repeating-gradient "paper texture" on each page, a slow radial
"candlelight glow" pulse behind the whole scene, drifting background
dot particles ("floating dust"), a gentle page drop-shadow pulse
("animated page edges"), a soft box-shadow bloom on the manuscript
textarea when focused ("ink animation"), and a barely-perceptible
whole-book scale pulse ("page breathing"). Every one of these
animations is disabled under `prefers-reduced-motion: reduce`.

**Task 8 -- Return Journey.** Publishing a chapter no longer reports
back to `StudioApplication` immediately. `LivingStoryCanvas` holds the
successful `publishScene()` result in a ref, plays `LivingBookOpening`
again with `direction="closing"` (pages fold back, cover swings shut,
camera pulls back, ending on the hero's portrait and the line
"Excellent work. Our adventure continues."), and only then calls
`onPublished()` -- which is what flips `StudioApplication`'s
`sceneCreatorOpen` back to `false`. This ordering matters: calling
`onPublished()` before the ceremony finishes would unmount the Canvas
mid-animation.

## Declined, with reasons

- **Real generated illustration ("atmosphere artwork").** The PRD's
  Task 5 asks for "atmosphere artwork" in the live preview and Task 3
  asks for an "illustration placeholder" on the writing page. Real
  illustration generation is Artwork Studio's own pipeline (Scene
  Illustration Generation, v1.6.6) -- duplicating it here would be a
  second, disconnected generation surface. The preview uses a quiet
  CSS gradient wash instead of a fabricated image, and the writing
  page's placeholder says exactly that: "Illustration comes later, in
  Artwork Studio."
- **Cast & Concepts fields, kept but minimized.** The real `SceneDraft`
  schema (unchanged, per Task 9) requires `participants`/`concepts` to
  validate and publish. The PRD's own Left/Right page mockup doesn't
  show them at all. Removing them would make Publish silently
  impossible for any Scene needing a non-default cast; hiding them
  behind an extra click would slow down every single chapter. They're
  kept as a small, low-visual-weight "Cast & Concepts" strip -- present
  and honest, not dressed up as more than metadata.
- **Full Current Lesson resolution.** The Story Continuity Panel's
  other five fields all resolve from data already reachable at
  `LivingStoryCanvas`'s own mount point (the global entity list).
  "Current Lesson" requires a `USES_SCENE` relationship traversal that,
  today, only `CharacterStudio`'s own 1-hop neighbor fetch for the
  *selected* character provides -- not guaranteed to be the same hero
  this Canvas was opened for. Rather than silently fetching neighbor
  data for a hero that isn't necessarily the one on screen elsewhere,
  the panel shows "Not yet linked" honestly. A future release could
  thread this through as an explicit prop the same way `bookTitle`/
  `chapterLabel` already are.
- **Hero-less entry points (toolbar "+ Forge Story", Story Studio's
  own inline button) skip the Invitation, Book Opening, and Return
  Journey entirely.** Both have no hero preselected -- there's no one
  to narrate an invitation or smile a farewell honestly. They land
  directly in the writing Canvas and report a successful publish
  immediately, the same as the old dialog did. The "hero is the
  narrator" design principle only applies when there's a real hero on
  screen.
- **Literal new-Book creation.** Unchanged from v3.9.1's own
  "Declined, with reasons": no backend capability to create a `Book`
  entity exists, only `create_scene`/`publish_scene`. "Publish
  Chapter" still creates a Scene, same as every other entry point in
  the Studio.

## Files changed

New:
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.tsx`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/LivingStoryCanvas.css`
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/HeroStoryInvitation/HeroStoryInvitation.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/LivingBookOpening/LivingBookOpening.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/LivingChapterPreview/LivingChapterPreview.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/StoryCompanion/StoryCompanion.tsx` (+ `.css`)
- `apps/studio/frontend/src/components/creator/LivingStoryCanvas/components/StoryContinuityPanel/StoryContinuityPanel.tsx` (+ `.css`)

Modified:
- `apps/studio/frontend/src/components/creator/index.ts` (`LivingStoryCanvas` export)
- `apps/studio/frontend/src/StudioApplication.tsx` (`SceneCreatorDialog` mount replaced with `LivingStoryCanvas`; `handleScenePublished` unchanged)

Unmodified, reused as-is (per Task 9):
- `apps/studio/frontend/src/api/scenes.ts` (`validateScene`/`publishScene`)
- `apps/studio/frontend/src/api/ai.ts` (`generateAiDraft`/`getAiStatus`)
- `apps/studio/frontend/src/components/creator/SceneCreatorDialog/SceneCreatorDialog.tsx` (left in place, no longer mounted by `StudioApplication.tsx`; still exported from `components/creator/index.ts`)
- `apps/studio/frontend/src/components/creator/CanonDiagnosticsList/CanonDiagnosticsList.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts` (`getHeroStories`, `getCharacterBonds`, `readText`)
- `apps/studio/frontend/src/studios/StoryStudio/storyProfile.ts` (`getBookLocations`, `readStorybookCoverMeta`)

## Technical notes

`LivingStoryCanvas` is mounted at `StudioApplication` level (the same
level `SceneCreatorDialog` was), which has no per-hero 1-hop neighbor
fetch the way `CharacterStudio`'s own `neighborData` does for the
*selected* character. Two small local resolvers bridge this
honestly rather than guessing: `resolvePrimaryVoiceLineForCharacter()`
mirrors `resolvePrimaryVoiceLine()`'s exact real-field rule
(`line_slot && approved`, first by sorted id) but reads it from
VoiceLine's own embedded `character: {id}` pointer against the
globally-loaded entity list; `countScenesInBook()` reads the same
denormalized `Scene.book: {id}` pointer `getPrimaryBook()` already
reads elsewhere, just tallied per-Book for the "Current Chapter"
count.

## Verification

- `npx tsc -b --force` (with `node_modules/.tmp/*.tsbuildinfo` cleared
  first) -- clean, zero errors, exit code 0.
- `git status --porcelain` confirmed exactly the intended file set
  changed (2 modified, 1 new directory) before staging -- no
  unrelated `knowledge/` content pipeline output swept in.
- Traced every Story Continuity Panel value and every Hero Story
  Invitation field back to a real Canon read (`readText`,
  `getCharacterBonds`, `getBookLocations`, `readStorybookCoverMeta`,
  `countScenesInBook`) -- no fabricated data anywhere in the new
  surface.
