/** v4.37.0 -- "The Concept Codex". Universe Explorer stops answering
 * only "what is a Vector?" and starts answering "show me everything
 * about Vectors": every scene that teaches the concept, the books
 * those scenes belong to, the heroes who appear in them, the Living
 * World places they happen in, the governed vocabulary,
 * misconceptions and discovery moments from their learning blocks,
 * the count of published illustrations, and the books' grade bands.
 *
 * Everything is a real Canon fact or a labeled derivation of one --
 * derived from the graph, never curated by hand, never AI. Same
 * Canon, same Codex. */

import type { CanonEntity } from "../../api";

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function readText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

export interface CodexVocabularyEntry {
  term: string;
  definition: string;
}

export interface ConceptCodex {
  /** Governed kid-friendly definition (or summary as fallback). */
  definition: string | null;
  /** Governed one-line title (e.g. "Size and Direction Together"). */
  subtitle: string | null;
  /** Scenes that teach this concept (Scene.concepts), by id. */
  scenes: CanonEntity[];
  /** Books those scenes belong to, deduplicated, by id. */
  books: CanonEntity[];
  /** Heroes appearing in those scenes, in order of first appearance. */
  heroes: CanonEntity[];
  /** Living World places those scenes are set in, deduplicated. */
  places: CanonEntity[];
  /** Governed vocabulary from the scenes' learning blocks,
   * deduplicated by term (first definition wins, scene order). */
  vocabulary: CodexVocabularyEntry[];
  /** Governed misconceptions: the concept's own
   * common_misconceptions plus the scenes' learning.misconception
   * lines, deduplicated. */
  misconceptions: string[];
  /** Governed discovery moments from the scenes' learning blocks. */
  discoveries: string[];
  /** Published illustrations among this concept's scenes -- the same
   * published-ArtworkTake rule as book covers. A count, because the
   * gallery lives in Artwork Studio. */
  publishedIllustrations: number;
  /** Grade bands of the books, deduplicated (governed target_age
   * mapped onto the real curriculum grade bands elsewhere -- here we
   * surface the books' own target_age strings). */
  gradeBands: string[];
}

export function resolveConceptCodex(
  concept: CanonEntity,
  entities: CanonEntity[],
): ConceptCodex | null {
  if (concept.type !== "Concept") return null;
  const byId = new Map(entities.map((entity) => [entity.id, entity]));

  const scenes = entities
    .filter(
      (entity) =>
        entity.type === "Scene" &&
        stringList(entity.data.concepts).includes(concept.id),
    )
    .sort((a, b) => a.id.localeCompare(b.id));

  const bookIds: string[] = [];
  const heroIds: string[] = [];
  const placeIds: string[] = [];
  const vocabulary: CodexVocabularyEntry[] = [];
  const seenTerms = new Set<string>();
  const misconceptions: string[] = [];
  const discoveries: string[] = [];

  for (const item of stringList(
    concept.data.common_misconceptions,
  )) {
    if (!misconceptions.includes(item)) misconceptions.push(item);
  }

  for (const scene of scenes) {
    const bookId = pointerId(scene.data.book);
    if (bookId && !bookIds.includes(bookId)) bookIds.push(bookId);

    for (const heroId of stringList(scene.data.participants)) {
      if (!heroIds.includes(heroId)) heroIds.push(heroId);
    }

    const placeId = pointerId(scene.data.location);
    if (placeId && !placeIds.includes(placeId)) placeIds.push(placeId);

    const learning = scene.data.learning;
    if (learning && typeof learning === "object") {
      const block = learning as Record<string, unknown>;
      if (Array.isArray(block.vocabulary)) {
        for (const entry of block.vocabulary) {
          if (!entry || typeof entry !== "object") continue;
          const term = readText(
            (entry as { term?: unknown }).term,
          );
          const definition = readText(
            (entry as { definition?: unknown }).definition,
          );
          if (term && definition && !seenTerms.has(term)) {
            seenTerms.add(term);
            vocabulary.push({ term, definition });
          }
        }
      }
      const misconception = readText(block.misconception);
      if (misconception && !misconceptions.includes(misconception)) {
        misconceptions.push(misconception);
      }
      const discovery = readText(block.discovery_moment);
      if (discovery && !discoveries.includes(discovery)) {
        discoveries.push(discovery);
      }
    }
  }

  const resolve = (ids: string[]) =>
    ids
      .map((id) => byId.get(id))
      .filter((entity): entity is CanonEntity => Boolean(entity));

  const books = resolve([...bookIds].sort());
  const heroes = resolve(heroIds);
  const places = resolve(placeIds);

  // Published illustrations among this concept's scenes (honest
  // image rule: only ArtworkTake-published SceneArtwork counts).
  const published = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake" || entity.data.published !== true) {
      continue;
    }
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) published.add(artworkId);
  }
  const sceneIds = new Set(scenes.map((scene) => scene.id));
  let publishedIllustrations = 0;
  for (const entity of entities) {
    if (entity.type !== "SceneArtwork") continue;
    const sceneId = pointerId(entity.data.scene);
    if (
      sceneId &&
      sceneIds.has(sceneId) &&
      published.has(entity.id)
    ) {
      publishedIllustrations += 1;
    }
  }

  const gradeBands: string[] = [];
  for (const book of books) {
    const target = book.data.target_age;
    if (target && typeof target === "object") {
      const min = (target as { min?: unknown }).min;
      const max = (target as { max?: unknown }).max;
      if (typeof min === "number" && typeof max === "number") {
        const label = `Ages ${min}–${max}`;
        if (!gradeBands.includes(label)) gradeBands.push(label);
      }
    }
  }

  return {
    definition:
      readText(concept.data.kid_friendly_definition) ??
      readText(concept.data.summary),
    subtitle: readText(concept.data.title),
    scenes,
    books,
    heroes,
    places,
    vocabulary,
    misconceptions,
    discoveries,
    publishedIllustrations,
    gradeBands,
  };
}
