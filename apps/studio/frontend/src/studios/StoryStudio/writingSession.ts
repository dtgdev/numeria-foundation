/** v4.38.0 -- the cross-studio writing handoff contract.
 *
 * Book Studio, My Drafts, and the Story Forge landing all hand off
 * "go write this" through one pending-write record; Story Forge
 * consumes it on mount and opens the Chapter Writing Workspace
 * directly -- never Story Vision. sessionStorage: the intent is a
 * navigation, not a preference, so it must not outlive the tab. */

const PENDING_KEY = "numeria.writing.pending";
/** localStorage: the last writing destination survives reloads so
 * Story Forge can offer "Continue writing -- Chapter N". */
const LAST_SCENE_KEY = "numeria.writing.lastScene";

export interface PendingWrite {
  bookId: string;
  sceneId: string | null;
}

export function setPendingWrite(
  bookId: string,
  sceneId: string | null = null,
): void {
  try {
    window.sessionStorage.setItem(
      PENDING_KEY,
      JSON.stringify({ bookId, sceneId }),
    );
  } catch {
    /* storage unavailable */
  }
}

export function consumePendingWrite(): PendingWrite | null {
  try {
    const raw = window.sessionStorage.getItem(PENDING_KEY);
    if (!raw) return null;
    window.sessionStorage.removeItem(PENDING_KEY);
    const parsed = JSON.parse(raw) as PendingWrite;
    return typeof parsed.bookId === "string" && parsed.bookId
      ? {
          bookId: parsed.bookId,
          sceneId:
            typeof parsed.sceneId === "string" ? parsed.sceneId : null,
        }
      : null;
  } catch {
    return null;
  }
}

export function rememberWritingScene(sceneId: string): void {
  try {
    window.localStorage.setItem(LAST_SCENE_KEY, sceneId);
  } catch {
    /* storage unavailable */
  }
}

export function lastWritingScene(): string | null {
  try {
    return window.localStorage.getItem(LAST_SCENE_KEY);
  } catch {
    return null;
  }
}
