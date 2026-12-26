import type { CanonEntity } from "../../api";
import type { WorkInProgress } from "../../workflow";
import { resolveCharacterLastActivity } from "../../studios/CharacterStudio/characterActivity";

import type { FrontDoorResultItem } from "./intentResolver";

/**
 * v7.4.0 -- "One Page. One Producer. One Next Step." v7.6.0 -- "The
 * Producer's Voice" rewrote this module's sentences to read like a
 * creative producer talking to the person, not a status panel
 * reporting on them: a real time-of-day greeting (`now.getHours()`,
 * the actual client clock -- never a fabricated "good morning" when
 * it's midnight), the real signed-in user's first name when one
 * exists (`AuthContext`'s own `UserSummary.display_name`, never a
 * hardcoded name), and a "Today we'll..." / "Ready?" cadence instead
 * of a "Welcome back. Next:" label pair. Every fact still comes from
 * data this app already computed honestly (`WorkInProgress`'s own
 * `title`/`stageLabel`/`reason`, `characterActivity.ts`'s real
 * last-approved-take timestamp) -- still no new fetch, still no
 * fabricated time estimate ("this should take 15 minutes" -- no real
 * data source for that exists in this Canon, so this release doesn't
 * fabricate one, same declined item as v7.4.0), still no invented
 * percentage.
 *
 * Deliberately narrower than `producerVoice.ts` (v7.1.0): that module
 * speaks over the *richer* 11-step Character Production Ladder
 * (`characterProductionLadder.ts`), which needs readiness/artwork/
 * story-appearance inputs this front door doesn't otherwise compute
 * for every Character on every page load. The front door's single
 * recommendation instead sources from `resolveDraftInventory()`'s own
 * top-priority item -- already the one real "what's next" signal
 * every Studio agrees on -- and narrates *that*.
 */

function timeOfDayGreeting(now: Date): string {
  const hour = now.getHours();
  if (hour < 5) return "Good evening";
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

/** v7.6.0 -- built from `AuthContext`'s real `UserSummary.display_name`
 * when the creator is actually signed in; `null` (an unaddressed
 * "Good afternoon.") when signed out or still loading -- an honest
 * omission rather than a fabricated name. First token only ("Dawit
 * G." -> "Dawit"), matching the PRD's own worked example's informal
 * address. */
export function composeGreeting(userName: string | null, now: Date = new Date()): string {
  const word = timeOfDayGreeting(now);
  const firstName = userName?.trim().split(/\s+/)[0] ?? null;
  return firstName ? `${word}, ${firstName}.` : `${word}.`;
}

/** PRD's own worked example ("Welcome back. Yesterday we finished
 * Vector's portrait. Next: Create expressions.") rewritten in v7.6.0
 * to the PRD's newer, warmer shape ("Good afternoon. X is waiting for
 * us. Today we'll Y. Ready?"), built from `characterActivity.ts`'s
 * real signal when the recommendation is a Character, an honest
 * fallback otherwise. Never invents a duration estimate ("about five
 * minutes") -- no real data source for that exists in this Canon, so
 * this release doesn't fabricate one. */
export interface ProducerCardContent {
  /** "Good afternoon, Dawit." / "Good afternoon." -- always present. */
  greeting: string;
  /** The real continuity fact -- either "X is waiting for us." or,
   * when a real Character last-activity memory exists, "Yesterday we
   * finished X's Y, <relative time>." */
  headline: string;
  /** "Today we'll <the real next step, in plain language>." */
  next: string;
  /** "Ready?" -- only ever this literal word; never a fabricated time
   * estimate or false urgency. */
  prompt: string;
  /** The underlying structural reason -- shown only behind "Advanced"
   * (Progressive Disclosure), never in the primary sentence. */
  why: string;
}

export function composeProducerCard(
  item: WorkInProgress,
  entities: CanonEntity[],
  userName: string | null = null,
  now: Date = new Date(),
): ProducerCardContent {
  const greeting = composeGreeting(userName, now);
  // Lower-case only the first letter: "Continue writing Chapter 1"
  // becomes "continue writing Chapter 1", keeping names and "Chapter".
  const next = `Today we'll ${item.stageLabel.charAt(0).toLowerCase()}${item.stageLabel.slice(1)}.`;

  if (item.kind === "hero") {
    const lastActivity = resolveCharacterLastActivity(item.entity.id, entities, now);
    if (lastActivity) {
      const name = item.title.replace(/^Publish /, "");
      return {
        greeting,
        headline: `Yesterday we finished ${name}'s ${lastActivity.stepLabel.toLowerCase()}, ${lastActivity.relativeLabel}.`,
        next,
        prompt: "Ready?",
        why: item.reason,
      };
    }
  }

  return {
    greeting,
    headline: `${item.title} is waiting for us.`,
    next,
    prompt: "Ready?",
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
