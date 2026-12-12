import type { CanonEntity } from "../../api";
import { resolveFeaturedAdventureChoice } from "../../workflow/canonSafeSelection";
import type { FeaturedAdventureResult } from "../../workflow/canonSafeSelection";

import {
  GALAXY_ACCENTS,
  GALAXY_LABELS,
  GALAXY_SUBTITLES,
  GALAXY_TITLES,
  type UniverseGalaxyKey,
} from "../CharacterStudio/universeProfile";

import { getBookCharacters, readText } from "./storyProfile";
import type { BookSceneAppearance } from "./storyProfile";
import { resolveBookConcepts } from "../../components/creator/LivingStoryCanvas/storyGrounding";
import { readStringList } from "../CharacterStudio/characterProfile";
import { mediaUrl } from "../../api/media";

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

/** v4.7.0 -- "Hero Collections & Living Galaxy Hub". A hero's real,
 * live portrait -- reusing the exact same `Artwork.character` embedded
 * pointer + `portrait_slot: true` + `approval_status: approved` bar
 * `resolvePortraitArtwork()` (CharacterStudio/characterProfile.ts)
 * already established, just scanning the global `allEntities` list
 * directly instead of a per-character neighbor-relationship fetch
 * (StudioContext never loads a global relationship list, only
 * per-character 1-hop neighbors on demand -- but `Artwork.character`
 * is a real embedded `{id: ...}` pointer field on every Artwork
 * record, the same "no relationship fetch needed" shape every other
 * resolver in this file already relies on). Returns `null` (never a
 * fabricated image) when no qualifying Artwork exists for this hero
 * yet -- callers fall back to the honest `GeometricAvatar` silhouette
 * treatment, exactly the tiered fallback the user's own feedback
 * described ("Hero silhouette / Galaxy colors / Hero symbol"). */
export interface HeroPortrait {
  imageUrl: string;
}

export function resolveHeroPortrait(
  characterId: string,
  allEntities: CanonEntity[],
): HeroPortrait | null {
  const artwork = allEntities.find((entity) => {
    if (entity.type !== "Artwork") {
      return false;
    }
    const pointer = entity.data.character;
    const pointerId =
      pointer && typeof pointer === "object"
        ? (pointer as { id?: unknown }).id
        : null;
    return (
      pointerId === characterId &&
      Boolean(entity.data.portrait_slot) &&
      readText(entity, "approval_status", "") === "approved"
    );
  });

  return artwork ? { imageUrl: mediaUrl("artwork", artwork.id) } : null;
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

/** v4.7.1 -- "Galaxy Selection Integrity", Task 3 ("Make zero-state
 * productive"). Every real Character whose `galaxy` field (the same
 * one `resolveBookGalaxy()` reads per-hero) names this galaxy --
 * independent of whether any of them has co-starred in a real Book
 * yet. Lets a currently story-less galaxy (e.g. Number Theory) still
 * introduce its real cast, instead of reporting "0 Heroes" just
 * because none has appeared in a Book. */
export function charactersInGalaxy(
  galaxy: UniverseGalaxyKey,
  allEntities: CanonEntity[],
): CanonEntity[] {
  return allEntities.filter(
    (entity) =>
      entity.type === "Character" &&
      readText(entity, "galaxy", "") === galaxy,
  );
}

/** v4.7.1 -- Task 3. Real Concepts already registered to a galaxy via
 * its real Characters' `curriculum_mapping` (a real, id-based,
 * per-Character field -- distinct from the Book-level
 * `educational_concepts` name-matching `resolveBookConcepts()` uses,
 * since a story-less galaxy has no Books to read that field from).
 * De-duplicated; ids that don't resolve to a real `Concept` are
 * silently dropped rather than fabricated. */
export function conceptsInGalaxy(
  galaxy: UniverseGalaxyKey,
  allEntities: CanonEntity[],
  entitiesById: Map<string, CanonEntity>,
): CanonEntity[] {
  const ids = new Set<string>();
  for (const character of charactersInGalaxy(galaxy, allEntities)) {
    for (const conceptId of readStringList(character, "curriculum_mapping")) {
      ids.add(conceptId);
    }
  }

  const concepts: CanonEntity[] = [];
  for (const id of ids) {
    const entity = entitiesById.get(id);
    if (entity && entity.type === "Concept") {
      concepts.push(entity);
    }
  }
  return concepts.sort((a, b) => a.name.localeCompare(b.name));
}

/** v4.7.1 -- Task 5 ("Validate classification visibly"). "Galaxy ·
 * Concept" only -- Constellation is deliberately omitted (see this
 * file's header note: 0 of 90 real Concept records carry a
 * `constellation` pointer, already declined for the same reason in
 * v4.6.0 and v4.7.0). `null` (never a fabricated placeholder) when a
 * Book has no resolvable Galaxy at all -- callers render an honest
 * "Unclassified story" state instead. */
export interface BookClassification {
  galaxyLabel: string;
  conceptLabel: string | null;
}

export function resolveBookClassification(
  book: CanonEntity,
  entitiesById: Map<string, CanonEntity>,
  allEntities: CanonEntity[],
  bookScenes?: BookSceneAppearance[],
): BookClassification | null {
  const galaxy = resolveBookGalaxy(book, entitiesById);
  if (!galaxy) {
    return null;
  }
  const concepts = resolveBookConcepts(book, allEntities, bookScenes);
  return {
    galaxyLabel: GALAXY_TITLES[galaxy],
    conceptLabel: concepts[0]?.concept.name ?? null,
  };
}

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

export function readBookNumber(book: CanonEntity): number {
  const value = book.data.book_number;
  return typeof value === "number" ? value : Number.MAX_SAFE_INTEGER;
}

/** Real `target_age` (`{min, max}`) mapped onto this Foundation's
 * real, already-governed curriculum grade bands
 * (`knowledge/curriculum/grade-bands.yaml`) -- mirrored here the same
 * way `universeProfile.ts`'s `GALAXY_LABELS` mirrored Galaxy Canon
 * data before its own v3.1.0 promotion: a frontend copy of real
 * backend Canon facts, not an invented taxonomy. */
export const GRADE_BANDS: {
  key: string;
  label: string;
  min: number;
  max: number;
  /** v4.7.0 -- "difficulty visual" (the user's own "Explorer star,
   * Adventurer star-star..." ask). Purely a visual encoding of the
   * band's already-real ordinal position in this real, governed
   * `grade-bands.yaml` sequence -- not a new fabricated difficulty
   * score. */
  stars: number;
}[] = [
  { key: "early", label: "Early (Ages 5-7)", min: 5, max: 7, stars: 1 },
  { key: "explorer", label: "Explorer (Ages 7-9)", min: 7, max: 9, stars: 2 },
  { key: "adventurer", label: "Adventurer (Ages 9-11)", min: 9, max: 11, stars: 3 },
  { key: "investigator", label: "Investigator (Ages 11-13)", min: 11, max: 13, stars: 4 },
  { key: "scholar", label: "Scholar (Ages 13-15)", min: 13, max: 15, stars: 5 },
  { key: "master", label: "Master (Ages 15+)", min: 15, max: 99, stars: 6 },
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

/** v4.7.0 -- "Hero Collections" (the user's own "biggest missing
 * piece" feedback: "Galaxy -> Hero -> Series -> Books"). Every real
 * co-starring hero on a Book (the full `primary_characters` list,
 * not just the first entry `resolveBookGalaxy()` uses for galaxy
 * placement) gets its own shelf -- so a 4-book series where Detective
 * Derivative co-stars in every book but Lady Limit and Captain
 * Integral only co-star in one each produces exactly that asymmetric
 * shape (4 books / 1 book / 1 book), not a fabricated even split.
 * Sorted by real book count descending, then hero name -- the same
 * "no invented affinity score" discipline `relatedBooks()` below
 * already follows. */
export interface HeroCollection {
  hero: CanonEntity;
  books: CanonEntity[];
  /** Every distinct real `series` name across this hero's books --
   * shown as a sub-caption only when a hero spans more than one
   * series (today, every hero's real books share a single series, so
   * this stays a single-entry array; the field exists so a future
   * multi-series hero renders honestly rather than needing new code). */
  seriesNames: string[];
}

export function groupBooksByHero(
  books: CanonEntity[],
  entitiesById: Map<string, CanonEntity>,
): HeroCollection[] {
  const collections = new Map<string, HeroCollection>();

  for (const book of books) {
    for (const hero of getBookCharacters(book, entitiesById)) {
      let collection = collections.get(hero.id);
      if (!collection) {
        collection = { hero, books: [], seriesNames: [] };
        collections.set(hero.id, collection);
      }
      collection.books.push(book);
    }
  }

  for (const collection of collections.values()) {
    collection.books.sort(
      (a, b) => readBookNumber(a) - readBookNumber(b),
    );
    collection.seriesNames = Array.from(
      new Set(collection.books.map((book) => bookSeries(book))),
    );
  }

  return Array.from(collections.values()).sort((a, b) => {
    if (b.books.length !== a.books.length) {
      return b.books.length - a.books.length;
    }
    return a.hero.name.localeCompare(b.hero.name);
  });
}

/** v4.7.0 -- "Origin Stories" collection (Task 7 extension). Real and
 * cross-galaxy: every Book whose real `book_number` is 1, i.e. the
 * first chapter of whatever series it belongs to -- no editorial
 * curation signal needed, `book_number` already carries this. */
export function originStoryBooks(books: CanonEntity[]): CanonEntity[] {
  return books.filter((book) => readBookNumber(book) === 1);
}

/** v4.7.0 -- Galaxy Hub stats: the real reader age span across a
 * galaxy's Books (min of all mins, max of all maxes) -- `null` when
 * no Book in the galaxy has a real `target_age` yet. */
export function galaxyAgeRange(
  galaxyBooks: CanonEntity[],
): { min: number; max: number } | null {
  let min: number | null = null;
  let max: number | null = null;

  for (const book of galaxyBooks) {
    const range = bookAgeRange(book);
    if (!range) {
      continue;
    }
    min = min === null ? range.min : Math.min(min, range.min);
    max = max === null ? range.max : Math.max(max, range.max);
  }

  return min !== null && max !== null ? { min, max } : null;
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

function materializeProgression(
  entitiesById: Map<string, CanonEntity>,
): LearningJourneyStep[] {
  return LEARNING_PROGRESSION.map((step) => ({
    ...step,
    book: step.introducedInBookId
      ? entitiesById.get(step.introducedInBookId) ?? null
      : null,
  }));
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

  return materializeProgression(entitiesById);
}

/** v4.7.0 -- "Learning Road" (the user's own "Whole Numbers -> ... ->
 * Calculus" ask). Scoped down to the one real prerequisite chain this
 * Canon actually has (`knowledge/curriculum/prerequisite-rules.yaml`
 * covers 8 Calculus concepts only -- no other domain has authored
 * prerequisite edges yet), rendered for a whole Galaxy rather than a
 * single Book: `null` when none of the galaxy's real Books touch the
 * known graph at all, so galaxies with no prerequisite data (every
 * galaxy except Calculus, today) honestly show nothing rather than a
 * fabricated cross-domain road. See the release doc's "Declined, with
 * reasons" for why the full curriculum-wide road is out of scope. */
export function learningRoadForGalaxy(
  galaxyBooks: CanonEntity[],
  allEntities: CanonEntity[],
  entitiesById: Map<string, CanonEntity>,
): LearningJourneyStep[] | null {
  const galaxyConceptIds = new Set<string>();
  for (const book of galaxyBooks) {
    for (const resolved of resolveBookConcepts(book, allEntities)) {
      galaxyConceptIds.add(resolved.concept.id);
    }
  }

  const touchesGraph = LEARNING_PROGRESSION.some((step) =>
    galaxyConceptIds.has(step.conceptId),
  );
  if (!touchesGraph) {
    return null;
  }

  return materializeProgression(entitiesById);
}

// ---------------------------------------------------------------
// v4.24.0 -- "Story Galaxy Explorer". Star-map layout, real-
// relationship constellations, real cover illustrations, and real
// production lines. Same honest-data contract as the rest of this
// module; the release doc's "Declined, with reasons" covers what was
// cut (zoom levels, completion %, prequel/sequel lines, etc.).
// ---------------------------------------------------------------

function explorerPointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

/** Small deterministic hash for per-star jitter -- stable across
 * renders and sessions because it depends only on the entity id. */
function idHash(id: string): number {
  let hash = 0;
  for (let i = 0; i < id.length; i += 1) {
    hash = (hash * 31 + id.charCodeAt(i)) >>> 0;
  }
  return hash;
}

export interface StoryStar {
  book: CanonEntity;
  /** Percent coordinates inside the map panel (8..92). */
  x: number;
  y: number;
}

/** Deterministic golden-angle spiral: stories spread evenly through
 * the galaxy panel with a per-id jitter so the layout looks organic
 * but never moves between visits. Sorted by id first so the layout
 * is stable regardless of caller ordering. */
export function storyStarLayout(books: CanonEntity[]): StoryStar[] {
  const sorted = [...books].sort((a, b) => a.id.localeCompare(b.id));
  const count = Math.max(sorted.length, 1);

  return sorted.map((book, index) => {
    const angle = index * 2.399963; // golden angle in radians
    const radius = count === 1 ? 0 : 14 + 28 * Math.sqrt(index / (count - 1 || 1));
    const hash = idHash(book.id);
    const jitterX = ((hash % 9) - 4) * 0.8;
    const jitterY = (((hash >> 4) % 9) - 4) * 0.8;

    const x = Math.min(90, Math.max(10, 50 + radius * Math.cos(angle) + jitterX));
    const y = Math.min(86, Math.max(14, 50 + radius * Math.sin(angle) * 0.72 + jitterY));

    return { book, x, y };
  });
}

export interface StoryConnection {
  aId: string;
  bId: string;
  kind: "hero" | "concept";
  /** Human-readable, checkable reason ("Both star Vector"). */
  label: string;
}

/** Constellation lines drawn only from real Canon fields: two
 * stories connect when they share a primary Character
 * (`primary_characters`) or a real educational concept. One
 * connection per pair (hero wins over concept). Prequel/sequel
 * connections are declined -- no such relationship type exists in
 * `relationship-types.yaml`. */
export function storyConnections(
  books: CanonEntity[],
  entitiesById: Map<string, CanonEntity>,
): StoryConnection[] {
  const connections: StoryConnection[] = [];
  const sorted = [...books].sort((a, b) => a.id.localeCompare(b.id));

  for (let i = 0; i < sorted.length; i += 1) {
    for (let j = i + 1; j < sorted.length; j += 1) {
      const a = sorted[i];
      const b = sorted[j];

      const heroesA = readStringList(a, "primary_characters");
      const heroesB = new Set(readStringList(b, "primary_characters"));
      const sharedHero = heroesA.find((id) => heroesB.has(id));
      if (sharedHero) {
        const hero = entitiesById.get(sharedHero);
        connections.push({
          aId: a.id,
          bId: b.id,
          kind: "hero",
          label: hero ? `Both star ${hero.name}` : "Shared hero",
        });
        continue;
      }

      const conceptsA = readStringList(a, "educational_concepts").map((c) =>
        c.toLowerCase(),
      );
      const conceptsB = new Set(
        readStringList(b, "educational_concepts").map((c) => c.toLowerCase()),
      );
      const sharedConcept = conceptsA.find((c) => conceptsB.has(c));
      if (sharedConcept) {
        const pretty =
          sharedConcept.charAt(0).toUpperCase() + sharedConcept.slice(1);
        connections.push({
          aId: a.id,
          bId: b.id,
          kind: "concept",
          label: `Both teach ${pretty}`,
        });
      }
    }
  }

  return connections;
}

/** Artwork ids with at least one really-published ArtworkTake --
 * the same "never serve a URL that would 404" discipline
 * `resolveLibraryPortrait()` (v1.27.0) and `bookExperience.ts`
 * (v4.22.0) already follow. */
function explorerPublishedArtworkIds(entities: CanonEntity[]): Set<string> {
  const ids = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake" || entity.data.published !== true) continue;
    const artworkId = explorerPointerId(entity.data.artwork);
    if (artworkId) ids.add(artworkId);
  }
  return ids;
}

/** The book's real cover illustration: the first (id-ordered) Scene
 * of this Book whose SceneArtwork has a really-published take.
 * Null -> callers fall back to the existing hero-portrait /
 * silhouette ladder (v4.7.0). */
export function resolveBookIllustration(
  book: CanonEntity,
  allEntities: CanonEntity[],
): string | null {
  const published = explorerPublishedArtworkIds(allEntities);

  const sceneArtworksByScene = new Map<string, CanonEntity>();
  for (const entity of allEntities) {
    if (entity.type !== "SceneArtwork") continue;
    const sceneId = explorerPointerId(entity.data.scene);
    if (sceneId) sceneArtworksByScene.set(sceneId, entity);
  }

  const scenes = allEntities
    .filter(
      (e) => e.type === "Scene" && explorerPointerId(e.data.book) === book.id,
    )
    .sort((a, b) => a.id.localeCompare(b.id));

  for (const scene of scenes) {
    const sceneArtwork = sceneArtworksByScene.get(scene.id);
    if (sceneArtwork && published.has(sceneArtwork.id)) {
      return mediaUrl("artwork", sceneArtwork.id);
    }
  }

  return null;
}

export interface BookProductionLine {
  chaptersWritten: number;
  chaptersTotal: number;
  illustrated: number;
  /** "" when the book has no Scenes yet. */
  label: string;
}

/** Real production progress for a Book card: chapters with real
 * `draft` prose and chapters with a published illustration. Never a
 * percentage rollup ("82% complete") -- weighting words against
 * artwork against narration would be an invented formula. */
export function bookProductionLine(
  book: CanonEntity,
  allEntities: CanonEntity[],
): BookProductionLine {
  const published = explorerPublishedArtworkIds(allEntities);

  const sceneArtworksByScene = new Map<string, CanonEntity>();
  for (const entity of allEntities) {
    if (entity.type !== "SceneArtwork") continue;
    const sceneId = explorerPointerId(entity.data.scene);
    if (sceneId) sceneArtworksByScene.set(sceneId, entity);
  }

  const scenes = allEntities.filter(
    (e) => e.type === "Scene" && explorerPointerId(e.data.book) === book.id,
  );

  let written = 0;
  let illustrated = 0;
  for (const scene of scenes) {
    const draft = scene.data.draft;
    if (typeof draft === "string" && draft.trim()) written += 1;
    const sceneArtwork = sceneArtworksByScene.get(scene.id);
    if (sceneArtwork && published.has(sceneArtwork.id)) illustrated += 1;
  }

  const parts: string[] = [];
  if (scenes.length > 0) {
    parts.push(`${written}/${scenes.length} chapters written`);
    if (illustrated > 0) parts.push(`${illustrated} illustrated`);
  }

  return {
    chaptersWritten: written,
    chaptersTotal: scenes.length,
    illustrated,
    label: parts.join(" · "),
  };
}

// ---------------------------------------------------------------
// v4.32.0 -- "Story Discovery & Emotional Engagement". The Story
// Identity fields (governed on Book: story_hook / genre / mood) and
// the deterministic Featured Adventure pick. Curiosity before
// curriculum: surfaces render the hook before any metadata.
// ---------------------------------------------------------------

export interface StoryIdentity {
  /** The central mystery in one sentence -- "" when unauthored (the
   * StoryDiscoveryValidator names that gap; the UI invites). */
  hook: string;
  genre: string;
  mood: string[];
}

export function resolveStoryIdentity(book: CanonEntity): StoryIdentity {
  return {
    hook: readText(book, "story_hook", ""),
    genre: readText(book, "genre", ""),
    mood: readStringList(book, "mood"),
  };
}

/** Featured Adventure (Canon-Safe Story Workspace, owner decision D3,
 * 2026-12-10). Every CANON Book qualifies (non-ranking eligibility);
 * there is no highest/lowest-ID or recency default. One qualifying
 * Book is featured; more than one becomes an explicit choice; a
 * duplicate ID is an integrity row that is never selectable. See
 * `workflow/canonSafeSelection.ts`. */
export function resolveFeaturedAdventure(
  books: CanonEntity[],
): FeaturedAdventureResult {
  return resolveFeaturedAdventureChoice(books);
}

/** The book's real emotional journey: its Scenes' narrative_beat
 * values in story order, consecutive duplicates collapsed -- a
 * spoiler-free arc preview from governed fields. */
export function resolveBeatFlow(
  book: CanonEntity,
  allEntities: CanonEntity[],
): string[] {
  const beats = allEntities
    .filter((entity) => {
      if (entity.type !== "Scene") return false;
      const pointer = entity.data.book;
      return (
        Boolean(pointer) &&
        typeof pointer === "object" &&
        (pointer as { id?: unknown }).id === book.id
      );
    })
    .sort((a, b) => a.id.localeCompare(b.id))
    .map((scene) => readText(scene, "narrative_beat", ""))
    .filter(Boolean);

  const flow: string[] = [];
  for (const beat of beats) {
    if (flow[flow.length - 1] !== beat) flow.push(beat);
  }
  return flow;
}
