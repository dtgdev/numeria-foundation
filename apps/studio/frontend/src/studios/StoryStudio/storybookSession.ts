/**
 * v3.9.0 -- "Hero Storybook Entry". Two small pieces of per-session,
 * per-Book UI state, `sessionStorage`-backed the same way
 * `HeroIntroduction.tsx`'s own `hasSeenHeroIntroduction()` already
 * is (v3.8.1): "once per session", cleared on tab/browser close,
 * never persisted as real Canon data. Written by `CharacterStudio.tsx`
 * the instant a learner accepts a Story Invitation (Task 1/2), read
 * by `StoryStudio.tsx` to decide whether the Living Storybook Cover
 * (Task 3) should already be "open" on arrival, and by the "Smooth
 * Return" action (Task 7) to know which hero to carry the learner
 * back to.
 */

const OPENED_KEY_PREFIX = "numeria.storybookOpened.";
const RETURN_HERO_KEY_PREFIX = "numeria.storybookReturnHero.";
const RETURN_TO_STORIES_TAB_KEY_PREFIX = "numeria.returnToStoriesTab.";

/** Has this Book's cover already been "opened" this session -- either
 * because a Cinematic Book Transition just landed the learner inside
 * it, or because they opened the cover by hand earlier this session?
 * A fresh nav-rail visit to Story Forge with no prior session state
 * correctly resolves `false`, so the cover still greets a learner who
 * arrives the ordinary way. */
export function hasStorybookBeenOpened(bookId: string): boolean {
  try {
    return window.sessionStorage.getItem(OPENED_KEY_PREFIX + bookId) === "1";
  } catch {
    return false;
  }
}

export function markStorybookOpened(bookId: string): void {
  try {
    window.sessionStorage.setItem(OPENED_KEY_PREFIX + bookId, "1");
  } catch {
    // Private-browsing / storage-disabled: the cover will just show
    // again next time -- a harmless degrade, never a crash.
  }
}

/** Which Character invited the learner into this Book, so "Smooth
 * Return" (Task 7) knows who to carry them back to -- `null` when
 * the learner reached this Book any other way (the nav rail, a
 * direct Story Library click), in which case Return simply goes to
 * the Character Studio's own last-selected hero rather than
 * fabricating one. */
export function getStorybookReturnHero(bookId: string): string | null {
  try {
    return window.sessionStorage.getItem(RETURN_HERO_KEY_PREFIX + bookId);
  } catch {
    return null;
  }
}

export function setStorybookReturnHero(bookId: string, characterId: string): void {
  try {
    window.sessionStorage.setItem(RETURN_HERO_KEY_PREFIX + bookId, characterId);
  } catch {
    // See markStorybookOpened() above -- a harmless degrade.
  }
}

/** v3.9.1 -- "Direct Story Forge Entry" (Task 4, "Preserve Return
 * Navigation"). Set the instant a learner leaves a hero's Stories tab
 * for Story Forge (both the "Create Story" and "Open in Story Forge"
 * paths, from `StudioApplication.tsx`'s shared entry point), consumed
 * exactly once on arrival back at that hero (`CharacterStudio.tsx`'s
 * own selected-character reset effect) so "Back to <Hero>" restores
 * the Stories tab instead of the default Hero Command Deck view --
 * the same "write on departure, read-and-clear on arrival"
 * session-scoped shape `storybookOpened`/`storybookReturnHero` above
 * already use, just keyed by Character id instead of Book id. */
export function markReturnToStoriesTab(characterId: string): void {
  try {
    window.sessionStorage.setItem(
      RETURN_TO_STORIES_TAB_KEY_PREFIX + characterId,
      "1",
    );
  } catch {
    // See markStorybookOpened() above -- a harmless degrade: the
    // learner just lands on the default Hero Command Deck tab
    // instead of Stories.
  }
}

export function consumeReturnToStoriesTab(characterId: string): boolean {
  try {
    const key = RETURN_TO_STORIES_TAB_KEY_PREFIX + characterId;
    const flagged = window.sessionStorage.getItem(key) === "1";

    if (flagged) {
      window.sessionStorage.removeItem(key);
    }

    return flagged;
  } catch {
    return false;
  }
}
