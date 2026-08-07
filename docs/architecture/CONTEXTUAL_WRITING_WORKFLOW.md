# Contextual Writing Workflow

*v4.38.0 -- the permanent writing-navigation specification.
Companions: ASSISTED_STORY_DIRECTION.md (proposal/validate/write
contract), CREATIVE_WORKFLOW_ENGINE.md (the next-step engine these
routes serve).*

## Core principle

**Creation begins with intent. Continuation begins with context.**
Once a Book and its chapter structure exist, planning is finished --
the creator lands in the exact chapter that needs writing, with every
governed fact already loaded. Numeria never sends a creator backward
unless they explicitly choose to revise something.

## The two modes

- **Create Mode** (new stories only): Forge Story / Build with AI /
  Start Blank / Use This Idea -> Story Vision -> Ground -> Blueprint
  -> Review -> Approve -> Book + Scenes. Unchanged by this release.
- **Continue Mode** (existing Book/Scene): any continuation surface ->
  `resolveWritingTarget()` -> Chapter Writing Workspace -> Save Draft.
  No Story Vision, no hero selection, no blueprint regeneration.
  **Hard invariant, locked by tests: Continue Writing ≠ Story
  Vision.**

## The deterministic writing resolver

`workflow/writingTarget.ts` -- `resolveWritingTarget(book, entities,
{requestedSceneId?, persistedSceneId?})` returns `{mode, bookId,
sceneId, chapterNumber, chapterCount, reason}`. Priority ladder:

1. explicitly requested Scene (deep link) belonging to the book
2. persisted last writing destination, if still unwritten (a finished
   chapter never traps the resume -- advance instead)
3. first unwritten Scene, in chapter order
4. all written -> mode `review` on the final chapter (forward, never
   back to planning)
5. no Scenes -> mode `revise-structure` (explicit structural work;
   never a silent fall-through to Story Vision)

"Written" = non-empty `Scene.draft` -- the only governed manuscript
state. The workspace shows exactly two statuses (Not Started / Draft);
Ready-for-Review/Approved stages are not fabricated because no
governed Scene field backs them.

## The handoff contract

`StoryStudio/writingSession.ts`:
- `setPendingWrite(bookId, sceneId?)` (sessionStorage, one-shot) --
  written by every cross-studio continuation entry (Book Studio's
  What's-Next `book.write`, My Drafts book cards); consumed by Story
  Forge on mount, which resolves through the ladder and opens the
  workspace directly, past Mission Control.
- `rememberWritingScene(sceneId)` / `lastWritingScene()`
  (localStorage) -- the persisted resume destination fed back into the
  ladder, so returning to Story Forge offers the exact chapter.
- In-studio intents (Mission Control's Continue Journey / Continue
  Creating, the toolbar "Continue Writing" button) route through the
  same resolver -- one resolver, no duplicate routing logic.

## The Chapter Writing Workspace

Header: Book title / "Chapter N of M" / chapter title / status. The
manuscript editor is the primary surface (word count, unsaved-change
marker); the Canon context rail carries story hook, synopsis, beats,
participants (with governed signature phrases), Living World setting,
and the learning block -- resolved, never retyped. Prev/next chapter
navigation with unsaved-change protection.

- **Save Draft** -> `POST /api/scenes/{id}/apply-context` field
  `draft`: targeted write of `Scene.draft` only, validated (non-empty,
  bounded) before persisting; every other Canon field untouched.
- **Draft with AI** -> `POST /api/scenes/{id}/assist` field `draft`:
  chapter prose drafted from the scene's REAL grounding (book title +
  story hook + synopsis, scene summary, narrative/emotional/dialogue
  beats, participants, Living World setting, concept definitions,
  learning block, existing prose) -- the creator never restates the
  story. The proposal is labeled "AI suggestion -- not Canon until you
  insert and save", editable, with real "Based on" provenance; the
  prompt explicitly forbids renaming chapters, adding characters, or
  restructuring. Insertion edits the local draft; only Save writes.
- **Revise Story Structure** -- the ONLY door from writing back into
  planning; it explicitly opens the Story Architect.

## Regression expectations

The determinism suite locks: fresh book -> Chapter 1; chapter 1
written -> Chapter 2; explicit deep link wins; persisted destination
resumes (and advances when finished); complete book -> review;
no chapters -> revise-structure; and the invariant that the resolver's
mode vocabulary cannot express Story Vision at all.
