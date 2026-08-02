# Direct Story Forge Entry (v3.9.1)

## Vision

v3.9.0 gave a hero's Hero Command Deck a cinematic invitation into their
primary story. This release does the same job from the other side of the
Studio: a hero's own Stories tab. Before v3.9.1, that tab was a read-only
"Story Participation" list -- scenes the hero happens to appear in, with no
path into actually writing or continuing one of their own stories. The
PRD's ask: make the Stories tab the simplest possible bridge into Story
Forge, carrying the hero along automatically, and make the way back just as
direct.

## What shipped, task by task

**Task 1 + 3 -- Primary Story Forge action, three real states.** A new
`StoryForgeEntry.tsx` Card sits at the top of the Stories tab, above the
existing (unchanged) "Story Participation" Card, and is the tab's single
most-visible action. It renders one of three states from real Canon data
-- never fabricated -- computed by a new `getHeroStories()` helper
(`characterProfile.ts`) that scans every `Book` entity's real
`primary_characters` list for this hero's id, with a scene count per Book
drawn from the hero's own already-loaded `storyAppearances`:

- **No stories.** "`<Hero>` has no stories yet. Create `<Hero>`'s first
  adventure." with a single "+ Create Story for `<Hero>`" action -- the
  honest, common case for most of today's real Canon (only Detective
  Derivative currently has a Book that lists him as primary cast).
- **One story.** The story shown as a clickable card (Book number, title,
  scene count) with "Open Story in Story Forge" as the primary action and
  "Create Another Story" as secondary.
- **Multiple stories.** A compact list of the hero's Books, each with
  "Continue Writing", and "+ Create New Story" as the Card's own action.

**Task 2 -- Carry hero context automatically.** Clicking "Create Story"
opens the existing `SceneCreatorDialog` (there is no separate
Book-creation capability anywhere in the backend -- only Scene creation
exists, confirmed by grep of `apps/studio/backend/app`), now extended with
two new optional props: `initialParticipantId` prefills the Participants
field with the hero's id the instant the dialog opens, and `contextLabel`
swaps the dialog's description to "Write a new scene featuring `<Hero>`,
and validate it against real Canon rules." The learner never has to type
or search for the hero -- the one real, editable field this dialog has for
"who is this scene about" is already filled in. The hero's ID, name, and
existing-stories context all arrive this way; richer fields the PRD names
(signature portrait, mathematical domain, galaxy, constellation, Character
DNA, existing relationships) are declined here -- see below.

Clicking "Open in Story Forge" or "Continue Writing" for an existing story
selects that Book and switches to the Stories section directly -- no cover
click, no re-navigating.

**Transition.** `QuickStoryTransition.tsx` is a new, deliberately much
shorter sibling to v3.9.0's `BookTransition.tsx`: the hero's portrait
softly fades (~300ms), a book glyph settles in with an accent glow
(~350ms), then the whole overlay dissolves (~250ms) -- total well under
the PRD's 0.6-1.2s window, no Skip control (the sequence is over before a
Skip button would be useful), `prefers-reduced-motion` collapses it to an
immediate ~150ms fade. Distinct from `BookTransition` per the PRD's own
instruction: "This is a navigation transition, not a full introduction
sequence."

**Task 4 -- Preserve return navigation.** A new session-scoped flag
(`markReturnToStoriesTab()` / `consumeReturnToStoriesTab()`,
`storybookSession.ts`) is written the instant either the "Create Story" or
"Open Story" path leaves the hero's Stories tab, and consumed exactly once
when `CharacterStudio.tsx`'s existing per-hero reset effect fires on
return -- restoring the Stories tab (and its scroll position, via the
existing `pendingScrollTarget` mechanism from v1.27.1) instead of
defaulting to the Overview tab. `StoryStudio.tsx`'s existing "Return to My
Hero" button (v3.9.0) is widened to drop its `coverOpen` gate (v3.9.1's own
entry paths deliberately skip the cover, so gating on it would hide the
button exactly when it matters) and its label now reads the hero's actual
name -- "← Back to Detective Derivative" -- rather than the generic v3.9.0
copy.

## Declined, with reasons

- **Literal new-Book creation.** "Create Story" cannot create a new `Book`
  entity -- no such backend capability exists anywhere in
  `apps/studio/backend/app` or `numeria_forge` (confirmed by grep for
  `create_book`/`publish_book`/`BookDraft`; only `create_scene`/
  `publish_scene` exist). "Create Story" honestly opens the same
  Scene-creation flow every other entry point in the Studio already uses,
  prefilled with the hero. A learner who wants a brand-new Book still needs
  to hand-author its `entity.yaml`, same as before this release.
- **Full hero-context display inside the Scene dialog.** The PRD asks for
  signature portrait, mathematical domain, galaxy, constellation,
  Character DNA, and existing relationships to all "prepopulate" alongside
  the hero ID/name. `SceneCreatorDialog` is a lightweight form (name,
  summary, book, participants, concepts) with no fields for any of that
  richer context, and the learner just came from a Stories tab that
  already shows all of it. Duplicating it inside the dialog would be
  decoration, not function -- declined in favor of the one thing that
  actually matters for scene creation: the hero is already the
  participant, and the dialog says so.
- **Reversed/mirrored transition on return.** Returning to the hero uses a
  direct, immediate navigation action (same "Back to `<Hero>`" pattern
  v3.9.0 already established for its own Return flow), not a second
  `QuickStoryTransition` played in reverse -- consistent with v3.9.0's own
  documented reasoning for the same trade-off.
- **"Featured character" resolution for multi-cast Books.** When a Book's
  `primary_characters` lists more than one hero, v3.9.0's existing
  `bookCharacters[0]`-based "featured character" logic (used for the
  Book's symbol/domain/greeting) is unchanged -- it is not guaranteed to be
  the specific hero who navigated in from their own Stories tab. Only the
  Return-to-hero continuity is guaranteed correct in this release (via the
  session-scoped return-hero id), since that's the part the PRD's
  acceptance criteria actually require.

## Files changed

New:
- `apps/studio/frontend/src/studios/CharacterStudio/components/StoryForgeEntry/StoryForgeEntry.tsx`
- `apps/studio/frontend/src/studios/CharacterStudio/components/StoryForgeEntry/StoryForgeEntry.css`
- `apps/studio/frontend/src/components/creator/QuickStoryTransition/QuickStoryTransition.tsx`
- `apps/studio/frontend/src/components/creator/QuickStoryTransition/QuickStoryTransition.css`

Modified:
- `apps/studio/frontend/src/studios/CharacterStudio/characterProfile.ts` (`HeroStory` type + `getHeroStories()`)
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx` (`StoryForgeEntry` + `QuickStoryTransition` wiring, tab-reset effect extension)
- `apps/studio/frontend/src/studios/StoryStudio/storybookSession.ts` (`markReturnToStoriesTab` / `consumeReturnToStoriesTab`)
- `apps/studio/frontend/src/studios/StoryStudio/StoryStudio.tsx` (Return button widened + hero-name label)
- `apps/studio/frontend/src/components/creator/SceneCreatorDialog/SceneCreatorDialog.tsx` (`initialParticipantId` / `contextLabel` props)
- `apps/studio/frontend/src/components/creator/index.ts` (`QuickStoryTransition` export)
- `apps/studio/frontend/src/app/StudioRouter.tsx` (`onCreateStoryForHero` prop threading)
- `apps/studio/frontend/src/StudioApplication.tsx` (`sceneCreatorContext` state, `handleCreateStoryForHero`, `openGenericSceneCreator`, extended `SceneCreatorDialog` mount)

## Verification

- `npx tsc -b --force` (with `node_modules/.tmp/*.tsbuildinfo` cleared
  first, per the standing verification command) -- clean, zero errors,
  exit code 0.
- Structural re-read of every call site touching `sceneCreatorOpen` in
  `StudioApplication.tsx` to confirm the generic "+ Forge Story" paths
  (toolbar button, StoryStudio's own inline button) never leak a stale
  hero context from a prior "Create Story for `<Hero>`" click.
- Traced every `StoryForgeEntry` data point back to `getHeroStories()`'s
  real `Book.primary_characters` scan and the hero's own
  `storyAppearances` -- no fabricated story data.
