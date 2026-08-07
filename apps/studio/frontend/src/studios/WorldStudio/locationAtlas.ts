/** v4.34.0 -- "The Living Mathematical World".
 *
 * Pure resolvers for governed Location identity: the Living Place
 * blocks authored on `knowledge/locations` (story_hook, landmark,
 * atmosphere, history, presence greeting, educational meaning) plus
 * everything the world already *knows* but never surfaced -- which
 * scenes are set at a place, which books travel through it, who
 * lives there, and which places connect to which.
 *
 * Every value returned here is a real Canon fact or a labeled
 * derivation of one. No coordinates are invented, no distances are
 * computed (none are governed), and greetings are authored text --
 * never generated. Deterministic: same Canon, same world.
 */

import type { CanonEntity } from "../../api";
import { mediaUrl } from "../../api/media";

function readText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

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

export interface LocationProfile {
  subtitle: string | null;
  storyHook: string | null;
  educationalMeaning: string | null;
  greeting: string | null;
  landmarkName: string | null;
  landmarkMeaning: string | null;
  moods: string[];
  lighting: string | null;
  sounds: string[];
  founding: string | null;
  legend: string | null;
  concepts: string[];
}

/** Parse the governed Living Place identity off a Location entity.
 * Null for non-Locations; individual fields are null/empty when the
 * Canon has not authored them (surfaces invite, never invent). */
export function resolveLocationProfile(
  entity: CanonEntity,
): LocationProfile | null {
  if (entity.type !== "Location") return null;
  const data = entity.data;

  const landmark =
    data.landmark && typeof data.landmark === "object"
      ? (data.landmark as Record<string, unknown>)
      : {};
  const atmosphere =
    data.atmosphere && typeof data.atmosphere === "object"
      ? (data.atmosphere as Record<string, unknown>)
      : {};
  const history =
    data.history && typeof data.history === "object"
      ? (data.history as Record<string, unknown>)
      : {};
  const presence =
    data.presence && typeof data.presence === "object"
      ? (data.presence as Record<string, unknown>)
      : {};

  return {
    subtitle: readText(data.subtitle),
    storyHook: readText(data.story_hook),
    educationalMeaning: readText(data.educational_meaning),
    greeting: readText(presence.greeting),
    landmarkName: readText(landmark.name),
    landmarkMeaning: readText(landmark.meaning),
    moods: stringList(atmosphere.mood),
    lighting: readText(atmosphere.lighting),
    sounds: stringList(atmosphere.sounds),
    founding: readText(history.founding),
    legend: readText(history.legend),
    concepts: stringList(data.primary_concepts),
  };
}

export interface LocationChronicle {
  /** Resident heroes: guardian first, then primary_resident order. */
  residents: CanonEntity[];
  /** Scenes set at this place (Scene.location.id), ordered by id. */
  scenesHere: CanonEntity[];
  /** Books that travel through this place: manuscript books whose
   * scenes are set here, plus the book of first appearance. */
  booksHere: CanonEntity[];
  /** Connected places (governed related_locations), ordered by id. */
  connected: CanonEntity[];
  /** Governed first_appearance.book number, when authored. */
  firstAppearanceBook: number | null;
}

function bookNumber(book: CanonEntity): number | null {
  const value = book.data.book_number;
  return typeof value === "number" ? value : null;
}

/** Everything the Canon graph knows about a place, derived -- never
 * curated by hand. Deterministic ordering by entity id throughout. */
export function resolveLocationChronicle(
  location: CanonEntity,
  entities: CanonEntity[],
): LocationChronicle {
  const byId = new Map(entities.map((entity) => [entity.id, entity]));

  const residentIds: string[] = [];
  const guardian = readText(location.data.guardian);
  if (guardian) residentIds.push(guardian);
  for (const id of stringList(location.data.primary_resident)) {
    if (!residentIds.includes(id)) residentIds.push(id);
  }
  const residents = residentIds
    .map((id) => byId.get(id))
    .filter((entity): entity is CanonEntity => Boolean(entity));

  const scenesHere = entities
    .filter(
      (entity) =>
        entity.type === "Scene" &&
        pointerId(entity.data.location) === location.id,
    )
    .sort((a, b) => a.id.localeCompare(b.id));

  const first = location.data.first_appearance;
  const firstAppearanceBook =
    first && typeof first === "object" &&
    typeof (first as { book?: unknown }).book === "number"
      ? ((first as { book: number }).book)
      : null;

  const bookIds = new Set<string>();
  for (const scene of scenesHere) {
    const id = pointerId(scene.data.book);
    if (id) bookIds.add(id);
  }
  if (firstAppearanceBook !== null) {
    for (const entity of entities) {
      if (entity.type === "Book" && bookNumber(entity) === firstAppearanceBook) {
        bookIds.add(entity.id);
      }
    }
  }
  const booksHere = [...bookIds]
    .map((id) => byId.get(id))
    .filter((entity): entity is CanonEntity => Boolean(entity))
    .sort((a, b) => a.id.localeCompare(b.id));

  const connected = stringList(location.data.related_locations)
    .map((id) => byId.get(id))
    .filter((entity): entity is CanonEntity => Boolean(entity))
    .sort((a, b) => a.id.localeCompare(b.id));

  return {
    residents,
    scenesHere,
    booksHere,
    connected,
    firstAppearanceBook,
  };
}

/** The hero's governed home: the lowest-id Location whose guardian or
 * primary_resident names them. Null when the world hasn't placed
 * them yet. */
export function resolveHeroHome(
  hero: CanonEntity,
  entities: CanonEntity[],
): CanonEntity | null {
  const homes = entities
    .filter(
      (entity) =>
        entity.type === "Location" &&
        (readText(entity.data.guardian) === hero.id ||
          stringList(entity.data.primary_resident).includes(hero.id)),
    )
    .sort((a, b) => a.id.localeCompare(b.id));
  return homes[0] ?? null;
}

/** Honest place imagery: the first published illustration among the
 * scenes set at this place (same published-ArtworkTake rule as book
 * covers). Null when no real pixels exist -- never a placeholder
 * pretending to be Canon. */
export function resolveLocationIllustration(
  location: CanonEntity,
  entities: CanonEntity[],
): string | null {
  const published = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake" || entity.data.published !== true) {
      continue;
    }
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) published.add(artworkId);
  }

  const sceneArtworksByScene = new Map<string, CanonEntity>();
  for (const entity of entities) {
    if (entity.type !== "SceneArtwork") continue;
    const sceneId = pointerId(entity.data.scene);
    if (sceneId) sceneArtworksByScene.set(sceneId, entity);
  }

  const scenes = entities
    .filter(
      (entity) =>
        entity.type === "Scene" &&
        pointerId(entity.data.location) === location.id,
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

export interface BookGeography {
  /** Where the adventure begins: the first chapter's setting, or the
   * governed first-appearance location for page-composed books. */
  begins: CanonEntity | null;
  /** Places visited, in chapter order of first visit. */
  visited: CanonEntity[];
}

/** The world of a book, derived from its scenes' governed settings.
 * Page-composed books (no scene pointers) fall back to the Location
 * whose governed first_appearance names their book number. */
export function resolveBookGeography(
  book: CanonEntity,
  entities: CanonEntity[],
): BookGeography {
  const byId = new Map(entities.map((entity) => [entity.id, entity]));

  const scenes = entities
    .filter(
      (entity) =>
        entity.type === "Scene" && pointerId(entity.data.book) === book.id,
    )
    .sort((a, b) => a.id.localeCompare(b.id));

  const visited: CanonEntity[] = [];
  for (const scene of scenes) {
    const locationId = pointerId(scene.data.location);
    if (!locationId) continue;
    const location = byId.get(locationId);
    if (location && !visited.includes(location)) visited.push(location);
  }

  if (visited.length === 0) {
    const number = bookNumber(book);
    if (number !== null) {
      const fallback = entities
        .filter((entity) => {
          if (entity.type !== "Location") return false;
          const first = entity.data.first_appearance;
          return (
            first !== null &&
            typeof first === "object" &&
            (first as { book?: unknown }).book === number
          );
        })
        .sort((a, b) => a.id.localeCompare(b.id));
      if (fallback[0]) visited.push(fallback[0]);
    }
  }

  return { begins: visited[0] ?? null, visited };
}
