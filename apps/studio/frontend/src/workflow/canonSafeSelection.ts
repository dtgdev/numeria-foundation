/** Canon-Safe Story Workspace Entry (requirements rev 3, plan rev 4,
 * Phases 2-3). Pure, synchronous selectors -- no fetches, no writes,
 * no React. Every function here is read-only over already-loaded
 * Canon data.
 *
 * Ground rules (spec §2.1/§2.3, owner decisions D1-D3):
 * - Canon IDs and relationship records are identity; titles are only
 *   for display and search.
 * - Never choose between candidates by ID order, title similarity,
 *   activity rank or any other implicit rule. Display order (title,
 *   then Canon ID) is for stable rendering only and never a default.
 * - An ID declared by more than one entity record is an ambiguous-ID
 *   integrity state: shown with every path, never selectable, never
 *   resolved to one of the files.
 * - Similar titles only ever produce a "Possible duplicate -- review"
 *   warning. They never hide, rank, pick or merge records.
 * - `PART_OF_BOOK` is the workspace's scene source of truth (D1); a
 *   disagreeing `Scene.data.book` pointer is an integrity warning only.
 */
import type { CanonEntity, CanonIntegrity, CanonRelationship } from "../api";
import {
  collectApprovedArtworkIds,
  collectPublishedArtworkIds,
  resolveArtworkStatus,
} from "../studios/BookStudio/bookExperience";

export const POSSIBLE_DUPLICATE_WARNING = "Possible duplicate — review";
export const DUPLICATE_ID_WARNING = "Duplicate ID — declared by more than one file";

// ------------------------------------------------------------ basics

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

export function bookTitle(book: CanonEntity): string {
  const title = book.data.title;
  return typeof title === "string" && title.trim() ? title.trim() : book.name;
}

export function bookStatus(book: CanonEntity): string {
  const status = book.data.status;
  return typeof status === "string" ? status : "";
}

/** Q3 (owner, 2026-12-10): the threshold is a design detail because a
 * match only ever yields a review warning. This build treats titles as
 * similar when they are identical after normalization (case, accents,
 * punctuation and whitespace ignored). */
export function normalizeTitle(title: string): string {
  return title
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

/** Display order only (title, then Canon ID). Never a recommendation. */
function byDisplayOrder(a: { title: string; id: string }, b: { title: string; id: string }): number {
  const byTitle = a.title.localeCompare(b.title);
  return byTitle !== 0 ? byTitle : a.id.localeCompare(b.id);
}

// ------------------------------------------------- ambiguity & warnings

/** Every Canon ID declared by more than one record (optionally of one
 * type), mapped to its sorted paths. Lists use this to render a
 * duplicate ID as one non-openable integrity row instead of one
 * selectable-looking entry per file. */
export function duplicateIdPaths(entities: CanonEntity[], type?: string): Map<string, string[]> {
  const groups = groupById(type ? entities.filter((entity) => entity.type === type) : entities);
  const duplicates = new Map<string, string[]>();
  for (const [id, records] of groups) {
    if (records.length > 1) duplicates.set(id, records.map((record) => record.path).sort());
  }
  return duplicates;
}

export interface AmbiguousIdEntry {
  id: string;
  paths: string[];
  titles: string[];
  warning: string;
}

/** Group records by Canon ID. More than one record under one key is an
 * ambiguous ID (D2/D3). */
export function groupById<T extends { id: string }>(records: T[]): Map<string, T[]> {
  const groups = new Map<string, T[]>();
  for (const record of records) {
    const group = groups.get(record.id);
    if (group) group.push(record);
    else groups.set(record.id, [record]);
  }
  return groups;
}

function ambiguousEntry(id: string, records: CanonEntity[]): AmbiguousIdEntry {
  return {
    id,
    paths: records.map((record) => record.path).sort(),
    titles: [...new Set(records.map(bookTitle))].sort(),
    warning: DUPLICATE_ID_WARNING,
  };
}

/** IDs (unique ones only) whose normalized title is shared with at
 * least one other distinct Book ID. */
export function similarTitleIds(books: CanonEntity[]): Map<string, string[]> {
  const idsByTitle = new Map<string, Set<string>>();
  for (const book of books) {
    const key = normalizeTitle(bookTitle(book));
    if (!key) continue;
    const ids = idsByTitle.get(key) ?? new Set<string>();
    ids.add(book.id);
    idsByTitle.set(key, ids);
  }
  const peers = new Map<string, string[]>();
  for (const ids of idsByTitle.values()) {
    if (ids.size < 2) continue;
    const sorted = [...ids].sort();
    for (const id of sorted) peers.set(id, sorted.filter((other) => other !== id));
  }
  return peers;
}

export interface SimilarTitleWarning {
  bookIds: string[];
  title: string;
  warning: string;
  evidence: string;
}

export function similarTitleWarnings(books: CanonEntity[]): SimilarTitleWarning[] {
  const groups = new Map<string, { title: string; ids: Set<string> }>();
  for (const book of books) {
    const title = bookTitle(book);
    const key = normalizeTitle(title);
    if (!key) continue;
    const group = groups.get(key) ?? { title, ids: new Set<string>() };
    group.ids.add(book.id);
    groups.set(key, group);
  }
  return [...groups.values()]
    .filter((group) => group.ids.size > 1)
    .map((group) => {
      const bookIds = [...group.ids].sort();
      return {
        bookIds,
        title: group.title,
        warning: POSSIBLE_DUPLICATE_WARNING,
        evidence: `Same title after normalization: "${group.title}" (${bookIds.join(", ")})`,
      };
    })
    .sort((a, b) => a.title.localeCompare(b.title));
}

// ------------------------------------------------------- productions

export interface BookProductions {
  productionIds: string[];
  /** "No Production linked to this book." when empty -- never borrowed
   * from a similar-title record. */
  label: string;
  warning: string | null;
}

export function productionsForBook(
  bookId: string,
  entities: CanonEntity[],
  relationships: CanonRelationship[] = [],
): BookProductions {
  const productionIds = new Set<string>();
  const productionEntityIds = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "Production") continue;
    productionEntityIds.add(entity.id);
    if (pointerId(entity.data.book) === bookId) productionIds.add(entity.id);
  }
  for (const relationship of relationships) {
    if (
      relationship.type === "HAS_PRODUCTION" &&
      relationship.source === bookId &&
      productionEntityIds.has(relationship.target)
    ) {
      productionIds.add(relationship.target);
    }
  }
  const ids = [...productionIds].sort();
  return {
    productionIds: ids,
    label:
      ids.length === 0
        ? "No Production linked to this book."
        : ids.length === 1
          ? ids[0]
          : `${ids.length} Productions: ${ids.join(", ")}`,
    warning:
      ids.length > 1 ? "More than one Production points to this book." : null,
  };
}

/** Every Production ID per Book ID (replaces the last-one-wins
 * `productionByBookId` map). */
export function productionsByBookId(entities: CanonEntity[]): Map<string, string[]> {
  const map = new Map<string, string[]>();
  for (const entity of entities) {
    if (entity.type !== "Production") continue;
    const bookId = pointerId(entity.data.book);
    if (!bookId) continue;
    const list = map.get(bookId) ?? [];
    if (!list.includes(entity.id)) list.push(entity.id);
    map.set(bookId, list.sort());
  }
  return map;
}

// --------------------------------------------- integrity (load issues)

export interface IncompleteKinds {
  relationships: boolean;
  scenes: boolean;
  artwork: boolean;
  books: boolean;
}

/** Which kinds of Canon record may be missing because a file could not
 * be read or parsed. Used to show "Unavailable" instead of "Empty". */
export function incompleteKinds(integrity: CanonIntegrity | null | undefined): IncompleteKinds {
  const result: IncompleteKinds = { relationships: false, scenes: false, artwork: false, books: false };
  for (const issue of integrity?.load_issues ?? []) {
    if (issue.category !== "unreadable" && issue.category !== "malformed") continue;
    const parts = issue.path.split("/");
    if (parts.includes("relationships")) result.relationships = true;
    if (parts.includes("scenes")) result.scenes = true;
    if (parts.includes("scene-artwork") || parts.includes("artwork-takes")) result.artwork = true;
    if (parts.includes("books")) result.books = true;
  }
  return result;
}

// ------------------------------------------------------- linked scenes

export type LinkedSceneState = "ok" | "broken-missing" | "broken-ambiguous";

export interface LinkedScene {
  relationshipId: string;
  sceneId: string;
  scene: CanonEntity | null;
  chapter: number | null;
  sceneNumber: number | null;
  state: LinkedSceneState;
  paths: string[];
}

export interface SceneIntegrityWarning {
  sceneId: string;
  message: string;
}

export interface LinkedScenesResult {
  state: "ok" | "empty" | "unavailable";
  scenes: LinkedScene[];
  /** True when some relationship/scene file could not be read, so the
   * list may be incomplete. */
  incomplete: boolean;
  warnings: SceneIntegrityWarning[];
}

function numberOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** D1: scenes come only from `PART_OF_BOOK` (Scene -> Book) edges,
 * ordered by `chapter` then `scene_number`. `relationships === null`
 * means they could not be loaded at all -> "unavailable". */
export function linkedScenes(
  bookId: string,
  entities: CanonEntity[],
  relationships: CanonRelationship[] | null,
  integrity?: CanonIntegrity | null,
): LinkedScenesResult {
  const kinds = incompleteKinds(integrity);
  if (relationships === null) {
    return { state: "unavailable", scenes: [], incomplete: true, warnings: [] };
  }

  const scenesById = groupById(entities.filter((entity) => entity.type === "Scene"));
  const edges = relationships.filter(
    (relationship) => relationship.type === "PART_OF_BOOK" && relationship.target === bookId,
  );

  const scenes: LinkedScene[] = edges.map((edge) => {
    const props = (edge.data.relationship_properties ?? {}) as Record<string, unknown>;
    const records = scenesById.get(edge.source) ?? [];
    const state: LinkedSceneState =
      records.length === 0 ? "broken-missing" : records.length > 1 ? "broken-ambiguous" : "ok";
    return {
      relationshipId: edge.id,
      sceneId: edge.source,
      scene: records.length === 1 ? records[0] : null,
      chapter: numberOrNull(props.chapter),
      sceneNumber: numberOrNull(props.scene_number),
      state,
      paths: records.map((record) => record.path).sort(),
    };
  });

  const rank = (value: number | null) => (value === null ? Number.POSITIVE_INFINITY : value);
  scenes.sort(
    (a, b) =>
      rank(a.chapter) - rank(b.chapter) ||
      rank(a.sceneNumber) - rank(b.sceneNumber) ||
      a.sceneId.localeCompare(b.sceneId),
  );

  const warnings: SceneIntegrityWarning[] = [];
  const linkedIds = new Set(scenes.map((scene) => scene.sceneId));
  for (const linked of scenes) {
    if (!linked.scene) continue;
    const pointer = pointerId(linked.scene.data.book);
    if (pointer && pointer !== bookId) {
      warnings.push({
        sceneId: linked.sceneId,
        message: `PART_OF_BOOK links this scene here, but its data.book points to ${pointer}.`,
      });
    }
  }
  for (const [sceneId, records] of scenesById) {
    if (linkedIds.has(sceneId)) continue;
    if (records.some((record) => pointerId(record.data.book) === bookId)) {
      warnings.push({
        sceneId,
        message: "This scene's data.book points to this book, but no PART_OF_BOOK relationship links it.",
      });
    }
  }

  const incomplete = kinds.relationships || kinds.scenes;
  const state = scenes.length > 0 ? "ok" : incomplete ? "unavailable" : "empty";
  return { state, scenes, incomplete, warnings };
}

// ----------------------------------------------------- artwork state

export type SceneArtworkStateKind =
  | "no-slot"
  | "slot-empty"
  | "draft"
  | "published"
  | "unavailable"
  | "integrity";

export interface SceneArtworkState {
  kind: SceneArtworkStateKind;
  label: string;
  sceneArtworkId: string | null;
  sceneArtworkIds: string[];
}

const ARTWORK_LABELS: Record<SceneArtworkStateKind, string> = {
  "no-slot": "No artwork slot",
  "slot-empty": "Artwork slot exists, no takes yet",
  draft: "Draft or unpublished artwork available",
  published: "Artwork published or approved",
  unavailable: "Artwork status unavailable",
  integrity: "More than one artwork slot points to this scene",
};

/** Derived only from existing SceneArtwork/ArtworkTake records; never
 * creates a slot. Reuses BookStudio's own status rules. */
export function sceneArtworkState(
  sceneId: string,
  entities: CanonEntity[],
  integrity?: CanonIntegrity | null,
): SceneArtworkState {
  const slots = entities.filter(
    (entity) => entity.type === "SceneArtwork" && pointerId(entity.data.scene) === sceneId,
  );
  const ids = [...new Set(slots.map((slot) => slot.id))].sort();
  const make = (kind: SceneArtworkStateKind, sceneArtworkId: string | null): SceneArtworkState => ({
    kind,
    label: ARTWORK_LABELS[kind],
    sceneArtworkId,
    sceneArtworkIds: ids,
  });

  if (slots.length > 1) return make("integrity", null);
  if (slots.length === 0) {
    return make(incompleteKinds(integrity).artwork ? "unavailable" : "no-slot", null);
  }

  const slot = slots[0];
  const takeCounts = new Map<string, number>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake") continue;
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) takeCounts.set(artworkId, (takeCounts.get(artworkId) ?? 0) + 1);
  }
  const status = resolveArtworkStatus(
    slot,
    collectPublishedArtworkIds(entities),
    collectApprovedArtworkIds(entities),
    takeCounts,
  );
  if (status === "published" || status === "approved") return make("published", slot.id);
  if (status === "draft") return make("draft", slot.id);
  return make("slot-empty", slot.id);
}

// ---------------------------------------------------- book candidates

export interface BookChoice {
  id: string;
  title: string;
  status: string;
  book: CanonEntity;
  warnings: string[];
}

export interface BookCandidates {
  /** Distinct books with unique IDs -- selectable, none preselected. */
  selectable: BookChoice[];
  /** IDs declared by more than one file -- never selectable. */
  ambiguous: AmbiguousIdEntry[];
}

function partitionBooks(matching: CanonEntity[], allBooks: CanonEntity[]): BookCandidates {
  const peers = similarTitleIds(allBooks);
  const selectable: BookChoice[] = [];
  const ambiguous: AmbiguousIdEntry[] = [];
  const allById = groupById(allBooks);
  const seen = new Set<string>();
  for (const book of matching) {
    if (seen.has(book.id)) continue;
    seen.add(book.id);
    const records = allById.get(book.id) ?? [book];
    if (records.length > 1) {
      ambiguous.push(ambiguousEntry(book.id, records));
      continue;
    }
    const otherPeers = peers.get(book.id) ?? [];
    selectable.push({
      id: book.id,
      title: bookTitle(book),
      status: bookStatus(book),
      book,
      warnings: otherPeers.length > 0 ? [`${POSSIBLE_DUPLICATE_WARNING}: ${otherPeers.join(", ")}`] : [],
    });
  }
  selectable.sort(byDisplayOrder);
  ambiguous.sort((a, b) => a.id.localeCompare(b.id));
  return { selectable, ambiguous };
}

/** Book-scoped search: every Book whose title, or whose linked
 * characters' names, match the query. An exact Character name match
 * never hides Books here. */
export function bookCandidates(query: string, entities: CanonEntity[]): BookCandidates {
  const needle = normalizeTitle(query);
  const books = entities.filter((entity) => entity.type === "Book");
  if (!needle) return partitionBooks([], books);
  const characterNames = new Map<string, string>();
  for (const entity of entities) {
    if (entity.type === "Character") characterNames.set(entity.id, normalizeTitle(entity.name));
  }
  const matching = books.filter((book) => {
    if (normalizeTitle(bookTitle(book)).includes(needle)) return true;
    return stringList(book, "primary_characters").some((id) =>
      (characterNames.get(id) ?? "").includes(needle),
    );
  });
  return partitionBooks(matching, books);
}

/** The given Book IDs as selectable choices / ambiguous-ID rows. */
export function bookCandidatesForIds(ids: Set<string>, entities: CanonEntity[]): BookCandidates {
  const books = entities.filter((entity) => entity.type === "Book");
  return partitionBooks(books.filter((book) => ids.has(book.id)), books);
}

// ------------------------------------------------- featured adventure

export type FeaturedAdventureResult =
  | { kind: "none" }
  | { kind: "featured"; book: CanonEntity; warnings: string[] }
  | { kind: "integrity"; ambiguous: AmbiguousIdEntry[] }
  | { kind: "choose"; candidates: BookChoice[]; ambiguous: AmbiguousIdEntry[] };

/** Non-ranking eligibility rules only (owner decision, 2026-12-10). */
export function isFeaturedEligible(book: CanonEntity): boolean {
  return bookStatus(book).toUpperCase() === "CANON";
}

/** D3 (owner decisions, 2026-12-10). Every eligible Book qualifies; no
 * highest/lowest-ID or recency default. Ambiguous IDs count toward
 * "more than one qualifies" but are never selectable. */
export function resolveFeaturedAdventureChoice(books: CanonEntity[]): FeaturedAdventureResult {
  const eligible = books.filter(isFeaturedEligible);
  const { selectable, ambiguous } = partitionBooks(eligible, books);
  const total = selectable.length + ambiguous.length;
  if (total === 0) return { kind: "none" };
  if (total === 1 && selectable.length === 1) {
    return { kind: "featured", book: selectable[0].book, warnings: selectable[0].warnings };
  }
  if (selectable.length === 0) return { kind: "integrity", ambiguous };
  return { kind: "choose", candidates: selectable, ambiguous };
}

// ------------------------------------------------ resume tie handling

export interface RankedCandidate<T> {
  item: T;
  rank: number;
}

/** Highest rank wins only when it is unique; equal top ranks are a tie
 * for the creator to resolve -- never broken by ID order. */
export function topRankedOrTie<T>(
  candidates: RankedCandidate<T>[],
): { kind: "single"; item: T } | { kind: "tie"; items: T[] } | null {
  if (candidates.length === 0) return null;
  const best = Math.max(...candidates.map((candidate) => candidate.rank));
  const top = candidates.filter((candidate) => candidate.rank === best).map((c) => c.item);
  return top.length === 1 ? { kind: "single", item: top[0] } : { kind: "tie", items: top };
}
