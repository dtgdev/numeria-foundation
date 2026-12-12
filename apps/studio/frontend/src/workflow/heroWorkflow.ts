import type { CanonEntity } from "../api";

import { resolveBookWorkflow } from "./bookWorkflow";
import { topRankedOrTie } from "./canonSafeSelection";
import type { WorkflowRecommendation, WorkflowResolver } from "./types";
import { registerWorkflowResolver } from "./types";

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function stringList(entity: CanonEntity, key: string): string[] {
  const value = entity.data[key];
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function hasPublishedPortrait(
  hero: CanonEntity,
  entities: CanonEntity[],
): boolean {
  const publishedArtworkIds = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake" || entity.data.published !== true) continue;
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) publishedArtworkIds.add(artworkId);
  }
  return entities.some(
    (candidate) =>
      candidate.type === "Artwork" &&
      pointerId(candidate.data.character) === hero.id &&
      candidate.data.portrait_slot === true &&
      publishedArtworkIds.has(candidate.id),
  );
}

function hasVoice(hero: CanonEntity): boolean {
  const voice = hero.data.voice;
  if (voice && typeof voice === "object") {
    const line = (voice as { signature_line?: unknown }).signature_line;
    return typeof line === "string" && line.trim().length > 0;
  }
  return false;
}

function appearsInAnyScene(
  hero: CanonEntity,
  entities: CanonEntity[],
): boolean {
  return entities.some(
    (entity) =>
      entity.type === "Scene" &&
      stringList(entity, "participants").includes(hero.id),
  );
}

/** v7.14.0 -- "Resume Existing Work Before Creating New Work". Every
 * Book this hero is credited on, via the Book's own direct
 * `primary_characters` field -- deliberately *not*
 * `appearsInAnyScene()`/Scene-derived, so a Book that's real in
 * Canon (title, summary, cast all authored) but hasn't had a single
 * Scene written yet is still found. That gap is exactly the bug this
 * release fixes: without it, a Book at the very start of its own
 * real Write->Illustrate->Learning->Publish ladder was invisible to
 * this resolver, which would recommend starting an entirely new
 * story instead of resuming the one that already exists. */
function booksFeaturing(hero: CanonEntity, entities: CanonEntity[]): CanonEntity[] {
  return entities.filter(
    (entity) =>
      entity.type === "Book" &&
      stringList(entity, "primary_characters").includes(hero.id),
  );
}

/** v7.14.0 -- stage order of `resolveBookWorkflow`'s own `actionId`,
 * used only to rank *multiple* incomplete Books against each other
 * ("the furthest active production wins" -- an experienced producer
 * picks the story closest to done, not the one just started). Not a
 * new ladder: every value here is `bookWorkflow.ts`'s own real
 * `actionId`, itself a direct reprojection of `resolveNextStep()`'s
 * `kind` (Book Studio's own, unchanged v4.28.0 per-chapter ladder). */
const BOOK_ACTIVITY_RANK: Record<string, number> = {
  "book.write": 0,
  "book.illustrate": 1,
  "book.learning": 2,
  "book.compile": 3,
  "book.publish": 4,
  "book.read": 5,
};

/** v7.14.0 -- the real production this hero should resume, or `null`
 * when nothing is unfinished (no Book yet, or every Book this hero
 * is credited on has already reached "book.publish"/"book.read" --
 * `resolveBookWorkflow`'s own definition of complete, unchanged).
 * Deliberately reuses `resolveBookWorkflow()` verbatim per Book
 * rather than re-deriving next-step logic here -- the exact same
 * resolver a direct Book-name lookup already calls (`bookToItem` in
 * `intentResolver.ts`), so a Character lookup and a Book lookup can
 * never disagree about the same Book's real state. */
type ActiveBook = { book: CanonEntity; rec: WorkflowRecommendation };

/** Canon-Safe Story Workspace (plan rev 4, Phase 3): the activity rank
 * is a real signal, but equal top ranks are a tie for the creator --
 * never broken by Book ID order (spec §2.1, AC 4). */
function mostActiveBookFor(
  hero: CanonEntity,
  entities: CanonEntity[],
): { kind: "single"; active: ActiveBook } | { kind: "tie"; candidates: ActiveBook[] } | null {
  const candidates = booksFeaturing(hero, entities)
    .map((book) => ({ book, rec: resolveBookWorkflow(book, entities) }))
    .filter(({ rec }) => !rec.complete);
  const result = topRankedOrTie(
    candidates.map((candidate) => ({
      item: candidate,
      rank: BOOK_ACTIVITY_RANK[candidate.rec.actionId] ?? 0,
    })),
  );
  if (!result) return null;
  return result.kind === "single"
    ? { kind: "single", active: result.item }
    : { kind: "tie", candidates: result.items };
}

function bookTitleOf(book: CanonEntity): string {
  return typeof book.data.title === "string" && book.data.title.trim()
    ? book.data.title.trim()
    : book.name;
}

/** v4.29.0 -- Hero Forge deterministic ladder:
 *   1. no published portrait -> Create their portrait (Artwork
 *      Studio, hero preselected)
 *   2. not in any Scene -> Write their first story (Story Forge,
 *      hero preselected)
 *   3. complete -> Write their next story (always executable).
 * Voice deliberately stays a milestone, never the recommendation:
 * voice authoring lives inside Hero Forge itself, so a "next step"
 * deep-linking to the Studio the creator is already standing in
 * would be a click that performs nothing -- the same dead-end rule
 * that kept narration a milestone in v4.28.0. */
export function resolveHeroWorkflow(
  hero: CanonEntity,
  entities: CanonEntity[],
): WorkflowRecommendation {
  // v7.14.0 -- "Resume Existing Work Before Creating New Work". Real
  // unfinished production always wins over this ladder's own
  // portrait/first-story/next-story recommendations below -- an
  // experienced producer says "let's finish what we already
  // started," never "let's start another story" while one is
  // half-written. Only when nothing unfinished exists (no Book this
  // hero is credited on yet, or every one has already reached
  // publish/read) does this fall through to the original v4.29.0
  // ladder unchanged.
  const resume = mostActiveBookFor(hero, entities);
  if (resume?.kind === "single") {
    const active = resume.active;
    return {
      ...active.rec,
      reason: `${bookTitleOf(active.book)} needs your attention next. ${active.rec.reason}`,
    };
  }

  const portrait = hasPublishedPortrait(hero, entities);
  const voice = hasVoice(hero);
  const inStory = appearsInAnyScene(hero, entities);

  if (resume?.kind === "tie") {
    // Display order only (title, then Canon ID) -- not a recommendation.
    const choices = resume.candidates
      .map(({ book }) => ({ id: book.id, title: bookTitleOf(book) }))
      .sort((a, b) => a.title.localeCompare(b.title) || a.id.localeCompare(b.id));
    return {
      actionId: "hero.choose-book",
      title: "Choose which book to continue",
      reason: `${choices.length} unfinished books are equally ready: ${choices
        .map((choice) => `${choice.title} (${choice.id})`)
        .join(", ")}.`,
      milestones: [
        { label: "Portrait published", done: portrait, detail: portrait ? "live" : "none yet" },
        { label: "Voice authored", done: voice, detail: voice ? "signature line on file" : "no voice block" },
        { label: "Appears in a story", done: inStory, detail: inStory ? "yes" : "not yet" },
      ],
      deepLink: { section: "stories", entityId: hero.id },
      choices,
    };
  }

  const milestones = [
    {
      label: "Portrait published",
      done: portrait,
      detail: portrait ? "live" : "none yet",
    },
    {
      label: "Voice authored",
      done: voice,
      detail: voice ? "signature line on file" : "no voice block",
    },
    {
      label: "Appears in a story",
      done: inStory,
      detail: inStory ? "yes" : "not yet",
    },
  ];

  if (!portrait) {
    return {
      actionId: "hero.portrait",
      title: `Create ${hero.name}'s portrait`,
      reason: "No published portrait exists for this hero.",
      milestones,
      deepLink: { section: "artwork", entityId: hero.id },
    };
  }

  if (!inStory) {
    return {
      actionId: "hero.first-story",
      title: `Write ${hero.name}'s first story`,
      reason: "This hero appears in no Scene yet.",
      milestones,
      deepLink: { section: "stories", entityId: hero.id },
    };
  }

  return {
    actionId: "hero.next-story",
    title: `Write ${hero.name}'s next story`,
    reason: "Portrait published and already starring in a story.",
    milestones,
    deepLink: { section: "stories", entityId: hero.id },
    complete: true,
  };
}

export const heroWorkflowResolver: WorkflowResolver = {
  id: "hero",
  supports: (entity) => entity.type === "Character",
  resolve: resolveHeroWorkflow,
};

registerWorkflowResolver(heroWorkflowResolver);
