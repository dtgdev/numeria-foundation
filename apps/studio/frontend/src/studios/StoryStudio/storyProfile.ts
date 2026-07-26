import type { CanonEntity, CanonRelationship } from "../../api";

/** Pure, side-effect-free helpers resolving a Book's real Canon data
 * into the shapes Story Studio's Hero Image / Story Timeline / Story
 * Atmosphere features need -- v0.63.0 ("Story Cinematics"). Mirrors
 * `characterProfile.ts`'s own conventions (defensive parsing, never
 * throws on a missing/malformed field, honest empty results rather
 * than fabricated content).
 *
 * Ground truth from the real Canon (4 real Books, 18 real Scenes, as
 * of this writing):
 * - A Book's `primary_characters`/`primary_location`/
 *   `primary_artifacts` are plain embedded id-list fields on the Book
 *   entity itself (not formal graph edges -- there is no
 *   Character -> Book relationship type in the ontology), so they're
 *   resolved with a direct id lookup against the full entity list,
 *   the same way `getPrimaryBook` in characterProfile.ts reads a
 *   Scene's embedded `book: {id}` pointer without an extra fetch.
 * - A Book's Scenes *are* a formal graph edge -- `PART_OF_BOOK`
 *   (Scene -> Book) -- resolvable from the Book's own 1-hop
 *   `neighborData`, same shape `getStoryAppearances` already uses for
 *   `FEATURES_CHARACTER`. Every real `PART_OF_BOOK` edge carries
 *   `relationship_properties: {chapter, scene_number, opening_scene}`
 *   -- real, already-authored ordering data.
 * - `narrative_beat` (one of 8 Pixar-style dramatic beats) and
 *   `atmosphere` (`{time_of_day, weather, mood}`) are new v0.63.0
 *   optional fields on the Scene entity itself, authored for all 18
 *   real scenes via direct editorial reading of each scene's existing
 *   `summary`/`emotional_beat` -- not every book's handful of scenes
 *   hits all 8 beats, and that's an honest gap, not a bug.
 */

function readText(
  entity: CanonEntity,
  key: string,
  fallback: string,
): string {
  const value = entity.data[key];

  return typeof value === "string" && value.trim()
    ? value.trim()
    : fallback;
}

function readIdList(entity: CanonEntity, key: string): string[] {
  const value = entity.data[key];

  if (!Array.isArray(value)) {
    return [];
  }

  return value.filter(
    (item): item is string =>
      typeof item === "string" && Boolean(item.trim()),
  );
}

/** Resolves a list of raw Canon ids (e.g. a Book's `primary_characters`)
 * against the full entity map, silently dropping any id that doesn't
 * resolve (an honest gap, not a crash) and preserving authored order. */
export function resolveEntitiesByIds(
  ids: string[],
  entitiesById: Map<string, CanonEntity>,
): CanonEntity[] {
  return ids
    .map((id) => entitiesById.get(id))
    .filter((entity): entity is CanonEntity => Boolean(entity));
}

export function getBookCharacters(
  book: CanonEntity,
  entitiesById: Map<string, CanonEntity>,
): CanonEntity[] {
  return resolveEntitiesByIds(
    readIdList(book, "primary_characters"),
    entitiesById,
  );
}

export function getBookLocations(
  book: CanonEntity,
  entitiesById: Map<string, CanonEntity>,
): CanonEntity[] {
  return resolveEntitiesByIds(
    readIdList(book, "primary_location"),
    entitiesById,
  );
}

export interface BookSceneAppearance {
  scene: CanonEntity;
  chapter: number | null;
  sceneNumber: number | null;
  openingScene: boolean;
}

/** This Book's Scenes -- resolvable entirely from the Book's own 1-hop
 * `neighborData`, since `PART_OF_BOOK` (Scene -> Book) is a direct
 * edge onto the Book node (incoming). Sorted by the real authored
 * `scene_number` (scenes missing it, which shouldn't happen for any
 * real `PART_OF_BOOK` edge today, sort last rather than crashing). */
export function getBookScenes(
  bookId: string,
  neighborRelationships: CanonRelationship[],
  neighborEntities: CanonEntity[],
): BookSceneAppearance[] {
  const relationshipBySceneId = new Map<string, CanonRelationship>();

  for (const relationship of neighborRelationships) {
    if (
      relationship.type === "PART_OF_BOOK" &&
      relationship.target === bookId
    ) {
      relationshipBySceneId.set(relationship.source, relationship);
    }
  }

  const appearances = neighborEntities
    .filter(
      (entity) =>
        entity.type === "Scene" && relationshipBySceneId.has(entity.id),
    )
    .map((scene) => {
      const relationship = relationshipBySceneId.get(scene.id);
      const properties =
        (relationship?.data.relationship_properties as
          | Record<string, unknown>
          | undefined) ?? {};

      return {
        scene,
        chapter:
          typeof properties.chapter === "number" ? properties.chapter : null,
        sceneNumber:
          typeof properties.scene_number === "number"
            ? properties.scene_number
            : null,
        openingScene: Boolean(properties.opening_scene),
      };
    });

  return appearances.sort(
    (a, b) =>
      (a.sceneNumber ?? Number.MAX_SAFE_INTEGER) -
      (b.sceneNumber ?? Number.MAX_SAFE_INTEGER),
  );
}

/** The Scene that sets this Book's opening tone -- the real
 * `opening_scene: true` relationship property when present, falling
 * back to `scene_number: 1`, falling back to the first scene in
 * sorted order. Every real Book resolves via one of the first two
 * today (v0.63.0 backfilled `opening_scene: true` for the 3 books
 * that were missing it -- only Book 1 had it set before). */
export function resolveOpeningScene(
  scenes: BookSceneAppearance[],
): BookSceneAppearance | null {
  return (
    scenes.find((appearance) => appearance.openingScene) ??
    scenes.find((appearance) => appearance.sceneNumber === 1) ??
    scenes[0] ??
    null
  );
}

export interface NarrativeBeatDefinition {
  key: string;
  label: string;
}

/** The 8 Pixar-style dramatic beats, in story order -- the Story
 * Timeline's fixed structural spine. A real Book's handful of scenes
 * (4-6 today) won't fill every beat, and an unfilled beat renders an
 * honest "not yet written" state rather than being hidden. */
export const NARRATIVE_BEATS: NarrativeBeatDefinition[] = [
  { key: "origin", label: "Origin" },
  { key: "call", label: "Call" },
  { key: "first_failure", label: "First Failure" },
  { key: "mentor", label: "Mentor" },
  { key: "discovery", label: "Discovery" },
  { key: "victory", label: "Victory" },
  { key: "lesson", label: "Lesson" },
  { key: "next_adventure", label: "Next Adventure" },
];

/** Maps each authored `narrative_beat` to the first Scene (in
 * `scene_number` order) that claims it -- real content today is
 * authored 1:1, but if two scenes ever claimed the same beat, the
 * earlier one wins rather than the map silently overwriting. */
export function mapScenesToBeats(
  scenes: BookSceneAppearance[],
): Map<string, BookSceneAppearance> {
  const map = new Map<string, BookSceneAppearance>();

  for (const appearance of scenes) {
    const beat = readText(appearance.scene, "narrative_beat", "");

    if (beat && !map.has(beat)) {
      map.set(beat, appearance);
    }
  }

  return map;
}

export interface SceneAtmosphere {
  timeOfDay: string;
  weather: string;
  mood: string[];
}

/** This Scene's `atmosphere:` block -- v0.63.0 ("Story Cinematics"),
 * the same nested-object defensive-parsing convention
 * `readVoiceProfile` established for Character's `voice:` block.
 * Returns `null` when nothing is authored, so call sites can tell
 * "no atmosphere yet" apart from "authored but blank". */
export function readSceneAtmosphere(
  scene: CanonEntity,
): SceneAtmosphere | null {
  const raw = scene.data.atmosphere;

  if (!raw || typeof raw !== "object") {
    return null;
  }

  const atmosphere = raw as Record<string, unknown>;

  const timeOfDay =
    typeof atmosphere.time_of_day === "string"
      ? atmosphere.time_of_day.trim()
      : "";

  const weather =
    typeof atmosphere.weather === "string" ? atmosphere.weather.trim() : "";

  const mood = Array.isArray(atmosphere.mood)
    ? atmosphere.mood.filter(
        (item): item is string =>
          typeof item === "string" && Boolean(item.trim()),
      )
    : [];

  if (!timeOfDay && !weather && mood.length === 0) {
    return null;
  }

  return { timeOfDay, weather, mood };
}

/** A Scene's `location: {id}` embedded pointer, resolved to the
 * Location entity's display name -- same direct id-lookup pattern as
 * `getBookCharacters` above, not a graph traversal (the compiler's
 * own `_entity_view` resolves this Scene <-> Location connection via
 * the formal `OCCURS_AT` edge for template rendering, but the
 * embedded pointer already sitting on the Scene's own `data` is
 * enough here and needs no extra fetch). */
export function resolveSceneLocationName(
  scene: CanonEntity,
  entitiesById: Map<string, CanonEntity>,
): string {
  const location = scene.data.location;

  const id =
    location && typeof location === "object"
      ? (location as { id?: unknown }).id
      : undefined;

  if (typeof id !== "string" || !id) {
    return "";
  }

  return entitiesById.get(id)?.name ?? "";
}

export { readText, readIdList };
