import type { CanonEntity } from "../../api";
import type { BookSceneAppearance } from "./storyProfile";

/**
 * v4.5.0 -- "Living Story Workspace". Pure, side-effect-free helpers
 * behind Story Studio's writer-facing framing -- same conventions as
 * every other `*Profile.ts` in this codebase (defensive parsing,
 * honest empty/real states, never fabricates data the Canon doesn't
 * actually carry).
 *
 * Two real constraints from this Foundation's Canon shaped this
 * release's scope, both documented at length in the release doc's
 * "Declined, with reasons":
 *
 * 1. There is no distinct Chapter entity -- a Book's real cast of
 *    "chapters" *is* its ordered Scene sequence (`PART_OF_BOOK`'s own
 *    `scene_number`/`chapter` relationship properties, already
 *    resolved by `storyProfile.getBookScenes()`). "Book Outline" here
 *    is built directly from that real ordering, not a second,
 *    parallel numbering scheme.
 * 2. `CanonEntity` carries no modification timestamp, and
 *    `LivingStoryCanvas` always composes a *brand-new* Scene (its own
 *    `draft` state resets to empty every time it opens -- there is no
 *    "reopen and keep editing an existing Scene's prose" capability
 *    anywhere in this Foundation yet). So a chapter's real status is
 *    honestly binary -- `"written"` (a real Scene already exists at
 *    that ordinal position) or `"not-started"` (it doesn't) -- never
 *    a fabricated "Drafting" state, and "Continue Writing" means
 *    "resume the Book you were last in and write its next chapter,"
 *    not "reopen an unfinished chapter's exact text."
 */

export type ChapterOutlineStatus = "written" | "not-started";

export interface ChapterOutlineNode {
  sceneId: string;
  title: string;
  chapterNumber: number;
  status: ChapterOutlineStatus;
  narrativeBeat: string;
}

/** Real, already-authored ordering (`BookSceneAppearance.sceneNumber`)
 * -- chapters missing a real number sort last rather than crashing,
 * same defensive convention `getBookScenes()` itself already uses. */
export function buildChapterOutline(
  scenes: BookSceneAppearance[],
): ChapterOutlineNode[] {
  return scenes.map((appearance, index) => ({
    sceneId: appearance.scene.id,
    title: appearance.scene.name,
    chapterNumber: appearance.sceneNumber ?? index + 1,
    status: "written",
    narrativeBeat:
      typeof appearance.scene.data.narrative_beat === "string"
        ? appearance.scene.data.narrative_beat
        : "",
  }));
}

/** The next real, honestly-unwritten chapter slot -- one number past
 * the highest real `chapterNumber` already written (or Chapter 1 for
 * a Book with none yet). Never invents a whole future outline; this
 * is the one slot "+ Write Chapter N" can honestly offer. */
export function nextChapterNumber(outline: ChapterOutlineNode[]): number {
  if (outline.length === 0) return 1;
  return Math.max(...outline.map((chapter) => chapter.chapterNumber)) + 1;
}

// ---------------------------------------------------------------
// Task 15 -- "Remove Technical Language". `status` is a real,
// governed Canon field (see `governance/COMPILER_LAWS.md`'s content
// states) -- this doesn't invent a new workflow, it only relabels the
// same real values in writer-friendly language for this one surface.
// ---------------------------------------------------------------

const FRIENDLY_STORY_STATUS: Record<string, string> = {
  CANON: "Published to Canon",
  DRAFT: "Draft",
  REVIEW: "In Review",
  APPROVED: "Approved",
  ARCHIVED: "Archived",
};

export function friendlyStoryStatus(rawStatus: string): string {
  const key = rawStatus.trim().toUpperCase();
  if (FRIENDLY_STORY_STATUS[key]) {
    return FRIENDLY_STORY_STATUS[key];
  }
  if (!rawStatus.trim()) {
    return "Draft";
  }
  // Title-case an unrecognized-but-real value rather than showing it
  // shouted in raw Canon casing (e.g. "CANON" -> "Canon").
  return rawStatus
    .toLowerCase()
    .split(/\s+/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

// ---------------------------------------------------------------
// Task 6/13/16 -- "Continue Writing" / "Story Resume" / "Intelligent
// Navigation". Built entirely from `activeBookId`, which
// `StudioContext` already persists to `localStorage` and refreshes
// safely (v1.13.0) -- no new persistence added here.
// ---------------------------------------------------------------

export interface ResumeTarget {
  book: CanonEntity;
}

/** Resolves a real, still-existing Book from the persisted
 * `activeBookId` -- `null` when there's nothing to resume (first
 * launch, or a stale id from a Book that no longer exists), an honest
 * "nothing to resume" rather than a broken button. */
export function resolveResumeTarget(
  entities: CanonEntity[],
  activeBookId: string | null,
): ResumeTarget | null {
  if (!activeBookId) return null;
  const book = entities.find(
    (entity) => entity.id === activeBookId && entity.type === "Book",
  );
  return book ? { book } : null;
}
