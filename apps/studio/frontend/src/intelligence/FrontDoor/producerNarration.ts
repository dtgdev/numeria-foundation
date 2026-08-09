import type { CanonEntity } from "../../api";
import type { WorkInProgress } from "../../workflow";
import { composeWelcomeBack } from "../../workflow";
import { resolveCharacterLastActivity } from "../../studios/CharacterStudio/characterActivity";

import type { FrontDoorResultItem } from "./intentResolver";

/**
 * v7.4.0 -- "One Page. One Producer. One Next Step." This module is
 * the front door's own persona voice -- the natural-language layer
 * the PRD asks for ("Next we'll..." / "Almost done..." never "Stage:
 * Resolver: Workflow:"). It composes sentences purely from data this
 * app already computed honestly (`WorkInProgress`'s own
 * `title`/`stageLabel`/`reason`, `characterActivity.ts`'s real
 * last-approved-take timestamp) -- no new fetch, no fabricated time
 * estimate, no invented percentage.
 *
 * Deliberately narrower than `producerVoice.ts` (v7.1.0): that module
 * speaks over the *richer* 11-step Character Production Ladder
 * (`characterProductionLadder.ts`), which needs readiness/artwork/
 * story-appearance inputs this front door doesn't otherwise compute
 * for every Character on every page load. The front door's single
 * recommendation instead sources from `resolveDraftInventory()`'s own
 * top-priority item -- already the one real "what's next" signal
 * every Studio agrees on -- and narrates *that*, reusing
 * `composeWelcomeBack()` for the one case (a Character) where a real
 * "yesterday" memory already exists. For every other kind (book,
 * artwork, voice), this is an honest continuity line with no
 * fabricated memory, not a guess dressed up as one.
 */

/** PRD's own worked example ("Welcome back. Yesterday we finished
 * Vector's portrait. Next: Create expressions.") -- built from
 * `characterActivity.ts`'s real signal when the recommendation is a
 * Character, honest fallback otherwise. Never invents a duration
 * estimate ("about five minutes") -- no real data source for that
 * exists in this Canon, so this release doesn't fabricate one. */
export interface ProducerCardContent {
  /** The full "Welcome back..." sentence, already including the next
   * step when `composeWelcomeBack` had a real memory to fold it into. */
  headline: string;
  /** A standalone "Next: ..." sentence -- only non-empty when
   * `headline` didn't already state the next step itself. */
  next: string;
  /** The underlying structural reason -- shown only behind "Why this
   * next?" (Progressive Disclosure), never in the primary sentence. */
  why: string;
}

export function composeProducerCard(
  item: WorkInProgress,
  entities: CanonEntity[],
  now: Date = new Date(),
): ProducerCardContent {
  if (item.kind === "hero") {
    const lastActivity = resolveCharacterLastActivity(item.entity.id, entities, now);
    const welcomeBack = composeWelcomeBack(lastActivity, item.stageLabel, item.title);
    if (welcomeBack) {
      return { headline: welcomeBack, next: "", why: item.reason };
    }
  }

  return {
    headline: `Welcome back. Let's continue with ${item.title}.`,
    next: `Next: ${item.stageLabel}.`,
    why: item.reason,
  };
}

/** The PRD's "Search Results: The Producer remains present" ask -- a
 * short natural-language line above a Results list ("You currently
 * have six books. Three are still being created."). Built purely
 * from `complete` flags and each item's own `title`/`actionLabel`
 * already on `FrontDoorResultItem` -- no percentage, no new
 * classification resolver. The PRD's richer worked example buckets
 * unfinished items by category ("two ready for publication, one
 * waiting for artwork"); this release names the single next concrete
 * item instead of inventing a category classifier -- see
 * docs/architecture/INTELLIGENT_STUDIO_FRONT_DOOR.md's Declined
 * section for why that's flagged as a future refinement rather than
 * built here. */
export function composeResultsSummary(
  items: FrontDoorResultItem[],
  noun: string,
): string | null {
  if (items.length === 0) return null;

  const total = items.length;
  const complete = items.filter((i) => i.complete).length;
  const plural = total === 1 ? noun : `${noun}s`;

  if (complete === total) {
    return `You have ${total} ${plural}. All of them are finished.`;
  }

  const finishedPart =
    complete > 0 ? `${complete} ${complete === 1 ? "is" : "are"} finished. ` : "";
  const next = items.find((i) => !i.complete) ?? null;
  const nextPart = next ? `Next up: ${next.title} — ${next.actionLabel}.` : "";

  return `You have ${total} ${plural}. ${finishedPart}${nextPart}`.trim();
}
