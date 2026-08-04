import type { CanonEntity } from "../../api";
import type { BookSceneAppearance } from "./storyProfile";
import { getBookCharacters } from "./storyProfile";
import { friendlyStoryStatus } from "./livingWorkspaceProfile";

/**
 * v4.14.0 -- "Story Mission Control". Pure, side-effect-free helpers
 * behind the new intent-first Stories landing page. Same conventions
 * as every other `*Profile.ts`/`*.ts` helper module in this codebase:
 * defensive parsing, honest empty states, never fabricates data the
 * Canon doesn't actually carry (see the release doc's "Declined, with
 * reasons" for what this deliberately leaves out -- most notably, no
 * "last edited" timestamps, since `CanonEntity` carries no
 * modification time anywhere in this Foundation, a constraint already
 * documented in `livingWorkspaceProfile.ts` since v4.5.0).
 */

/** The single shared shape every Story entry route consumes instead
 * of each reconstructing intent from scattered global state
 * (`selectedId`, `activeBookId`, `activeGalaxyKey`, ...). See PRD
 * Task 9. */
export type StoryEntryIntent =
  | { type: "continue-writing"; bookId: string; sceneId?: string }
  | { type: "new-with-ai"; heroId?: string | null; prompt?: string }
  | { type: "new-blank"; heroId?: string | null }
  | { type: "continue-draft"; draftId: string }
  | { type: "browse-library" };

export interface ContinueWritingCard {
  book: CanonEntity;
  heroName: string;
  /** Honest "where the author left off" line -- the real last-written
   * scene's number + title when scene data has been resolved for
   * this book, or a plain "Ready for its next chapter" when it
   * hasn't (or none exist yet). Never a fabricated timestamp. */
  positionLabel: string;
}

export function resolveContinueWritingCard(
  book: CanonEntity | null,
  entitiesById: Map<string, CanonEntity>,
  scenes: BookSceneAppearance[],
): ContinueWritingCard | null {
  if (!book) return null;

  const heroes = getBookCharacters(book, entitiesById);
  const heroName = heroes[0]?.name ?? "";

  const last = scenes.length > 0 ? scenes[scenes.length - 1] : null;
  const positionLabel = last
    ? `Scene ${last.sceneNumber ?? scenes.length} -- ${last.scene.name}`
    : "Ready for its next chapter";

  return { book, heroName, positionLabel };
}

export interface DraftCard {
  book: CanonEntity;
  heroName: string;
  statusLabel: string;
}

/** Real, Canon-persisted Books whose `status` field is present and
 * isn't `CANON` -- i.e. actually saved, actually still in progress.
 * Deliberately does NOT include in-progress AI Story Architect
 * sessions: nothing persists a blueprint before "Approve & Publish"
 * writes the real Book, so there is no honest data source for a
 * "Blueprint · N scenes" row before that point (see release doc). */
export function resolveDrafts(
  entities: CanonEntity[],
  entitiesById: Map<string, CanonEntity>,
  excludeBookId: string | null,
): DraftCard[] {
  return entities
    .filter((entity) => entity.type === "Book" && entity.id !== excludeBookId)
    .filter((entity) => {
      const status =
        typeof entity.data.status === "string" ? entity.data.status.trim().toUpperCase() : "";
      return status !== "" && status !== "CANON";
    })
    .map((book) => ({
      book,
      heroName: getBookCharacters(book, entitiesById)[0]?.name ?? "",
      statusLabel: friendlyStoryStatus(String(book.data.status ?? "")),
    }));
}

export interface FeaturedHero {
  id: string;
  name: string;
}

/** Every real Character, alphabetically -- same source `Story
 * Architect`'s own `listHeroOptions()` already uses -- capped to a
 * calm handful for the card's chip row; "Choose another hero" (built
 * by the component, not here) reveals the rest. No fabricated
 * "trending"/"featured" ranking: this Foundation's Canon carries no
 * such signal, so alphabetical is the only honest order. */
export function resolveFeaturedHeroes(entities: CanonEntity[], limit = 6): FeaturedHero[] {
  return entities
    .filter((entity) => entity.type === "Character")
    .map((entity) => ({ id: entity.id, name: entity.name }))
    .sort((a, b) => a.name.localeCompare(b.name))
    .slice(0, limit);
}

export interface ParsedStoryIdea {
  heroId: string | null;
  heroName: string | null;
  continueBookId: string | null;
  continueBookName: string | null;
}

const EMPTY_PARSE: ParsedStoryIdea = {
  heroId: null,
  heroName: null,
  continueBookId: null,
  continueBookName: null,
};

/** Deliberately narrow natural-language resolution (PRD Task 4,
 * scoped down -- see release doc). Only ever resolves two things,
 * both by exact, case-insensitive substring match against real Canon
 * names rather than any kind of guess:
 *
 * 1. A Hero -- but only when *exactly one* real Character's name
 *    appears in the text. Zero or multiple matches are left `null`
 *    intentionally ("don't silently guess when multiple valid
 *    choices exist" -- PRD Task 4); the visible Hero chip row on the
 *    same card is the correction UI, not a second confirm dialog.
 * 2. A "continue" target -- only when the word "continue" appears
 *    *and* an existing Book's exact title appears in the text.
 *
 * Concept, audience, and tone are intentionally never extracted here
 * -- there's no reliable, non-AI way to do that without fabricating
 * a match, and Story Architect's own Vision stage already asks for
 * all three explicitly right after this. */
export function parseStoryIdea(idea: string, entities: CanonEntity[]): ParsedStoryIdea {
  const trimmed = idea.trim();
  if (!trimmed) return EMPTY_PARSE;

  const lower = trimmed.toLowerCase();

  const heroMatches = entities.filter(
    (entity) => entity.type === "Character" && lower.includes(entity.name.toLowerCase()),
  );
  const hero = heroMatches.length === 1 ? heroMatches[0] : null;

  let continueBookId: string | null = null;
  let continueBookName: string | null = null;
  if (lower.includes("continue")) {
    const bookMatches = entities.filter(
      (entity) => entity.type === "Book" && lower.includes(entity.name.toLowerCase()),
    );
    if (bookMatches.length === 1) {
      continueBookId = bookMatches[0].id;
      continueBookName = bookMatches[0].name;
    }
  }

  return {
    heroId: hero?.id ?? null,
    heroName: hero?.name ?? null,
    continueBookId,
    continueBookName,
  };
}
