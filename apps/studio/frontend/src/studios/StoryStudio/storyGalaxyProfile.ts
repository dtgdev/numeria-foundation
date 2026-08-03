import type { CanonEntity } from "../../api";

import {
  GALAXY_ACCENTS,
  GALAXY_LABELS,
  GALAXY_SUBTITLES,
  GALAXY_TITLES,
  type UniverseGalaxyKey,
} from "../CharacterStudio/universeProfile";

import { getBookCharacters, readText } from "./storyProfile";
import { resolveBookConcepts } from "../../components/creator/LivingStoryCanvas/storyGrounding";

/**
 * v4.6.0 -- "Living Story Galaxy Library". Pure, side-effect-free
 * helpers turning Story Forge's flat Book list into the same Galaxy
 * hierarchy the Mathematical Universe (Character Studio's Cosmos)
 * already governs -- same "defensive parsing, honest empty states,
 * never fabricate" convention as every other `*Profile.ts` in this
 * codebase.
 *
 * Two real Canon constraints shaped this release's scope (both
 * documented at length in the release doc's "Declined, with
 * reasons"):
 *
 * 1. A Book has no `galaxy` field of its own. The real, honest
 *    resolution path is Book -> its first `primary_characters` entry
 *    with a real `Character.galaxy` value (the same field
 *    `numeria_forge.galaxy.resolver.compute_exploration_state()`
 *    already reads for the Cosmos) -- never a fabricated per-book
 *    galaxy assignment.
 * 2. The real Constellation Canon (`knowledge/constellations/`) has
 *    exactly 3 DRAFT, unpopulated records, and 0 of the 90 real
 *    Concept records carry a `constellation` pointer -- v3.2.0's own
 *    commit note says outright "do not invent heroes merely to
 *    populate constellations." So no Book can be honestly bucketed
 *    into a Constellation today; this file never attempts it. What
 *    *is* real is the Constellation records themselves, browsable as
 *    an honest "charted, not yet populated" shelf -- see
 *    `GalaxyLibrary.tsx`'s direct use of `listConstellations()`.
 */

function isUniverseGalaxyKey(
  value: string,
): value is UniverseGalaxyKey {
  return Object.prototype.hasOwnProperty.call(GALAXY_LABELS, value);
}

/** First primary Character with a real, registered `galaxy` value --
 * `null` when no primary Character resolves (a Book with no heroes
 * yet) or none of them has a `galaxy` field the Cosmos recognizes. */
export function resolveBookGalaxy(
  book: CanonEntity,
  entitiesById: Map<string, CanonEntity>,
): UniverseGalaxyKey | null {
  for (const character of getBookCharacters(book, entitiesById)) {
    const slug = readText(character, "galaxy", "");
    if (slug && isUniverseGalaxyKey(slug)) {
      return slug;
    }
  }
  return null;
}

/** Every registered Canon galaxy (`GALAXY_LABELS`, 12 real
 * disciplines -- `"uncharted"` deliberately excluded, it is a Cosmos
 * fallback bucket, not a governed Canon Galaxy) mapped to its real
 * Books, so a galaxy with zero stories still renders in the grid
 * (matching the PRD's own "Topology Galaxy -- 3 Stories" style
 * listing, honestly showing 0 where 0 is the truth) rather than
 * silently disappearing. */
export function groupBooksByGalaxy(
  books: CanonEntity[],
  entitiesById: Map<string, CanonEntity>,
): Map<UniverseGalaxyKey, CanonEntity[]> {
  const grouped = new Map<UniverseGalaxyKey, CanonEntity[]>();

  for (const key of Object.keys(GALAXY_LABELS) as UniverseGalaxyKey[]) {
    if (key !== "uncharted") {
      grouped.set(key, []);
    }
  }

  for (const book of books) {
    const galaxy = resolveBookGalaxy(book, entitiesById);
    if (galaxy && grouped.has(galaxy)) {
      grouped.get(galaxy)!.push(book);
    }
  }

  return grouped;
}

export interface GalaxyStats {
  bookCount: number;
  conceptCount: number;
  /** Share of this galaxy's Books already at `status: CANON`, as a
   * real "Authoring Progress" -- not the PRD's "reader completion"
   * sense, which would require learner/reading-progress state this
   * Foundation's architecture explicitly excludes from the Forge
   * (see ADR-0007, "Learner state excluded from Forge"). `null` when
   * the galaxy has no Books yet (an honest "no data", not a
   * fabricated 0%). */
  canonPercent: number | null;
}

export function galaxyStats(
  galaxyBooks: CanonEntity[],
  allEntities: CanonEntity[],
): GalaxyStats {
  if (galaxyBooks.length === 0) {
    return { bookCount: 0, conceptCount: 0, canonPercent: null };
  }

  const conceptIds = new Set<string>();
  let canonCount = 0;

  for (const book of galaxyBooks) {
    for (const resolved of resolveBookConcepts(book, allEntities)) {
      conceptIds.add(resolved.concept.id);
    }
    if (readText(book, "status", "").toUpperCase() === "CANON") {
      canonCount += 1;
    }
  }

  return {
    bookCount: galaxyBooks.length,
    conceptCount: conceptIds.size,
    canonPercent: Math.round((canonCount / galaxyBooks.length) * 100),
  };
}

export { GALAXY_ACCENTS, GALAXY_LABELS, GALAXY_SUBTITLES, GALAXY_TITLES };
export type { UniverseGalaxyKey };

/** A Book's real `series` field (e.g. "Calculus Made Easy") -- Task 4
 * "Story Series" reads directly off this, no new Canon field. Books
 * without a `series` value (none exist today, but new Books may
 * start without one) fall into an honest, clearly-labeled bucket
 * rather than a blank shelf title. */
export function bookSeries(book: CanonEntity): string {
  return readText(book, "series", "Standalone Stories");
}

export function groupBooksBySeries(
  books: CanonEntity[],
): Map<string, CanonEntity[]> {
  const grouped = new Map<string, CanonEntity[]>();

  for (const book of books) {
    const series = bookSeries(book);
    if (!grouped.has(series)) {
      grouped.set(series, []);
    }
    grouped.get(series)!.push(book);
  }

  for (const seriesBooks of grouped.values()) {
    seriesBooks.sort(
      (a, b) =>
        readBookNumber(a) - readBookNumber(b),
    );
  }

  return grouped;
}

function readBookNumber(book: CanonEntity): number {
  const value = book.data.book_number;
  return typeof value === "number" ? value : Number.MAX_SAFE_INTEGER;
}

/** Real `target_age` (`{min, max}`) mapped onto this Foundation's
 * real, already-governed curriculum grade bands
 * (`knowledge/curriculum/grade-bands.yaml`) -- mirrored here the same
 * way `universeProfile.ts`'s `GALAXY_LABELS` mirrored Galaxy Canon
 * data before its own v3.1.0 promotion: a frontend copy of real
 * backend Canon facts, not an invented taxonomy. */
export const GRADE_BANDS: { key: string; label: string; min: number; max: number }[] = [
  { key: "early", label: "Early (Ages 5-7)", min: 5, max: 7 },
  { key: "explorer", label: "Explorer (Ages 7-9)", min: 7, max: 9 },
  { key: "adventurer", label: "Adventurer (Ages 9-11)", min: 9, max: 11 },
  { key: "investigator", label: "Investigator (Ages 11-13)", min: 11, max: 13 },
  { key: "scholar", label: "Scholar (Ages 13-15)", min: 13, max: 15 },
  { key: "master", label: "Master (Ages 15+)", min: 15, max: 99 },
];

export function bookAgeRange(
  book: CanonEntity,
): { min: number; max: number } | null {
  const raw = book.data.target_age;
  if (
    raw &&
    typeof raw === "object" &&
    typeof (raw as Record<string, unknown>).min === "number" &&
    typeof (raw as Record<string, unknown>).max === "number"
  ) {
    const { min, max } = raw as { min: number; max: number };
    return { min, max };
  }
  return null;
}

/** The Book's grade band, chosen as whichever band's own range
 * overlaps the Book's real `target_age` range the most -- ties break
 * toward the earlier (younger) band. `null` when the Book has no real
 * `target_age` to place. */
export function resolveGradeBand(book: CanonEntity): string | null {
  const range = bookAgeRange(book);
  if (!range) {
    return null;
  }

  let best: { key: string; overlap: number } | null = null;

  for (const band of GRADE_BANDS) {
    const overlap =
      Math.min(range.max, band.max) - Math.max(range.min, band.min);
    if (overlap > 0 && (!best || overlap > best.overlap)) {
      best = { key: band.key, overlap };
    }
  }

  return best?.key ?? null;
}

/** Task 12/13 -- "Recommendation Engine" / "Story Relationships".
 * Every signal here is real: shared `primary_characters`, shared
 * (name-matched) `educational_concepts` -> Concept overlap, and
 * series-adjacency via the real `book_number` ordering -- no AI call,
 * no fabricated affinity score, same deterministic-scoring convention
 * every `*CoPilot.ts` heuristic engine in this codebase already uses.
 * "Same Symbol" (the PRD's fifth relationship) is not computed here:
 * Concept has no structured symbol/glyph field (see the release doc),
 * so there is nothing honest to compare. */
export interface RelatedBooks {
  sameHero: CanonEntity[];
  sameConcept: CanonEntity[];
  previousInSeries: CanonEntity | null;
  nextInSeries: CanonEntity | null;
}

export function relatedBooks(
  book: CanonEntity,
  allBooks: CanonEntity[],
  entitiesById: Map<string, CanonEntity>,
  allEntities: CanonEntity[],
): RelatedBooks {
  const heroIds = new Set(
    getBookCharacters(book, entitiesById).map((hero) => hero.id),
  );
  const conceptIds = new Set(
    resolveBookConcepts(book, allEntities).map(
      (resolved) => resolved.concept.id,
    ),
  );

  const sameHero: CanonEntity[] = [];
  const sameConcept: CanonEntity[] = [];

  for (const other of allBooks) {
    if (other.id === book.id) {
      continue;
    }

    const otherHeroIds = getBookCharacters(other, entitiesById).map(
      (hero) => hero.id,
    );
    if (otherHeroIds.some((id) => heroIds.has(id))) {
      sameHero.push(other);
    }

    const otherConceptIds = resolveBookConcepts(other, allEntities).map(
      (resolved) => resolved.concept.id,
    );
    if (otherConceptIds.some((id) => conceptIds.has(id))) {
      sameConcept.push(other);
    }
  }

  const series = bookSeries(book);
  const seriesBooks = allBooks
    .filter((candidate) => bookSeries(candidate) === series)
    .sort((a, b) => readBookNumber(a) - readBookNumber(b));
  const index = seriesBooks.findIndex(
    (candidate) => candidate.id === book.id,
  );

  return {
    sameHero,
    sameConcept,
    previousInSeries:
      index > 0 ? seriesBooks[index - 1] : null,
    nextInSeries:
      index >= 0 && index < seriesBooks.length - 1
        ? seriesBooks[index + 1]
        : null,
  };
}

/** Task 10 -- "Learning Journey". Mirrors the real, already-governed
 * prerequisite graph in `knowledge/curriculum/prerequisite-rules.yaml`
 * plus `learning-objectives.yaml` -- the same frontend-mirror
 * convention `GRADE_BANDS` above uses. Deliberately covers only the
 * 8 Concepts that graph actually names; every other real Concept
 * (82 of 90) has no authored prerequisite data yet, and this never
 * guesses one. */
interface LearningStep {
  conceptId: string;
  name: string;
  objective: string;
  requires: string[];
  introducedInBookId: string | null;
}

const LEARNING_PROGRESSION: LearningStep[] = [
  {
    conceptId: "NUM-CON-000004",
    name: "Variable",
    objective: "Understand that symbols can represent changing values.",
    requires: [],
    introducedInBookId: "NUM-BOOK-000002",
  },
  {
    conceptId: "NUM-CON-000005",
    name: "Constant",
    objective: "Distinguish fixed values from changing values.",
    requires: [],
    introducedInBookId: "NUM-BOOK-000002",
  },
  {
    conceptId: "NUM-CON-000003",
    name: "Function",
    objective: "Explain how inputs and outputs are connected by a rule.",
    requires: ["NUM-CON-000004", "NUM-CON-000005"],
    introducedInBookId: "NUM-BOOK-000002",
  },
  {
    conceptId: "NUM-CON-000006",
    name: "Limit",
    objective: "Describe what it means to approach a value.",
    requires: ["NUM-CON-000003"],
    introducedInBookId: "NUM-BOOK-000003",
  },
  {
    conceptId: "NUM-CON-000001",
    name: "Derivative",
    objective: "Explain how quantities change.",
    requires: ["NUM-CON-000006"],
    introducedInBookId: null,
  },
  {
    conceptId: "NUM-CON-000007",
    name: "Tangent",
    objective: "Understand direction at a single point.",
    requires: ["NUM-CON-000001"],
    introducedInBookId: "NUM-BOOK-000003",
  },
  {
    conceptId: "NUM-CON-000008",
    name: "Integral",
    objective: "Explain how many small quantities combine into a whole.",
    requires: ["NUM-CON-000001", "NUM-CON-000003"],
    introducedInBookId: "NUM-BOOK-000004",
  },
];

export interface LearningJourneyStep extends LearningStep {
  book: CanonEntity | null;
}

/** The ordered real prerequisite chain (parents before children,
 * topologically) for whichever `LEARNING_PROGRESSION` concepts this
 * Book's real, resolved Concepts touch -- `null` when the Book's
 * Concepts don't intersect the known graph at all (an honest "no
 * charted learning path yet", never a fabricated one). */
export function learningJourneyForBook(
  book: CanonEntity,
  allEntities: CanonEntity[],
  entitiesById: Map<string, CanonEntity>,
): LearningJourneyStep[] | null {
  const bookConceptIds = new Set(
    resolveBookConcepts(book, allEntities).map(
      (resolved) => resolved.concept.id,
    ),
  );

  const touchesGraph = LEARNING_PROGRESSION.some((step) =>
    bookConceptIds.has(step.conceptId),
  );
  if (!touchesGraph) {
    return null;
  }

  return LEARNING_PROGRESSION.map((step) => ({
    ...step,
    book: step.introducedInBookId
      ? entitiesById.get(step.introducedInBookId) ?? null
      : null,
  }));
}
