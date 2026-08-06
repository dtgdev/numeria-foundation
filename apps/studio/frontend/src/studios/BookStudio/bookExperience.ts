import type { CanonEntity } from "../../api";

import { mediaUrl } from "../../api/media";

/** Pure helpers for v4.22.0 -- "Immersive Book Experience".
 *
 * Everything here is derived deterministically from the same
 * `entities: CanonEntity[]` StudioContext already loads -- the same
 * client-side reasoning `bookProfile.ts` (v0.71.0) established for
 * the page-composition view. Two honest-data rules govern every
 * field below:
 *
 *   1. Every number is a real count or a labeled derivation of real
 *      counts (reading time is `ceil(words / 150)` and the UI says
 *      so). Nothing is estimated, scored, or invented.
 *   2. Every image URL is only returned when a real published
 *      ArtworkTake exists behind it -- the same
 *      "publishedTakeArtworkIds, built from a real scan, never
 *      fabricated" discipline `characterProfile.ts`'s
 *      `resolveLibraryPortrait()` (v1.27.0) documents.
 *
 * Two book shapes coexist in this Canon and both are first-class
 * here: page-composed books (Book.page_ids -> BookPage -> Scene,
 * v0.70.0's composition pipeline -- Book 1 today) and
 * manuscript books (Scenes pointing back via `data.book.id` and
 * carrying `draft` prose written in the Story Architect -- Books
 * 2-5 today). Chapters below come from the Scene walk, which covers
 * both shapes, ordered by Scene id (the Story Architect allocates
 * scene ids in story order, and Book 1's hand-authored scenes are
 * likewise id-ordered).
 */

export interface BookChapter {
  scene: CanonEntity;
  /** 1-based story position. */
  number: number;
  title: string;
  summary: string;
  /** Real `narrative_beat` field, "" when the Scene doesn't carry one. */
  narrativeBeat: string;
  /** Real `emotional_beat` field, "" when absent. */
  emotionalBeat: string;
  /** Full manuscript prose (`draft` field), "" when not written yet. */
  draft: string;
  wordCount: number;
  /** SceneArtwork with a real published take -> servable image URL. */
  illustrationUrl: string | null;
  /** SceneArtwork entity id when the Scene has an illustration slot
   * at all (published or not) -- what the Artwork Studio deep-link
   * targets. */
  sceneArtworkId: string | null;
}

export interface BookConceptView {
  entity: CanonEntity | null;
  /** The Book's own `educational_concepts` string (e.g. "subtraction"). */
  key: string;
  name: string;
  kidFriendlyDefinition: string;
  summary: string;
}

export interface BookCharacterView {
  entity: CanonEntity;
  name: string;
  title: string;
  role: string;
  /** Only non-null when a portrait-slot Artwork with a real published
   * ArtworkTake exists for this character. */
  portraitUrl: string | null;
}

export interface RelatedBookView {
  entity: CanonEntity;
  title: string;
  /** Human-readable, deterministic reason ("Also teaches Subtraction",
   * "Also stars Vector"). */
  reason: string;
}

export interface ProductionTrack {
  label: string;
  ready: number;
  total: number;
  detail: string;
}

export interface BookExperience {
  chapters: BookChapter[];
  totalWords: number;
  /** ceil(totalWords / 150) -- label it as derived wherever shown. */
  readingMinutes: number;
  draftedChapterCount: number;
  illustratedChapterCount: number;
  concepts: BookConceptView[];
  characters: BookCharacterView[];
  relatedBooks: RelatedBookView[];
  targetAge: { min: number; max: number } | null;
  /** Book cover: the first chapter illustration with real pixels,
   * null -> typographic cover. */
  coverUrl: string | null;
  artworkTrack: ProductionTrack;
  /** Only present for page-composed books (Narration hangs off
   * BookPage, which manuscript books don't have yet). */
  narrationTrack: ProductionTrack | null;
}

function text(entity: CanonEntity | null | undefined, key: string): string {
  if (!entity) return "";
  const value = entity.data[key];
  return typeof value === "string" && value.trim() ? value.trim() : "";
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

export function countWords(prose: string): number {
  const trimmed = prose.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

/** Artwork ids that have at least one really-published ArtworkTake --
 * the only artwork `mediaUrl("artwork", ...)` can serve real pixels
 * for today (same gap `resolveLibraryPortrait()` documents). */
function collectPublishedArtworkIds(entities: CanonEntity[]): Set<string> {
  const ids = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake") continue;
    if (entity.data.published !== true) continue;
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) ids.add(artworkId);
  }
  return ids;
}

export function resolveBookExperience(
  book: CanonEntity,
  entities: CanonEntity[],
): BookExperience {
  const publishedArtworkIds = collectPublishedArtworkIds(entities);

  const sceneArtworksByScene = new Map<string, CanonEntity>();
  for (const entity of entities) {
    if (entity.type !== "SceneArtwork") continue;
    const sceneId = pointerId(entity.data.scene);
    if (sceneId) sceneArtworksByScene.set(sceneId, entity);
  }

  // -- Chapters: every Scene pointing back at this Book, in id order.
  const scenes = entities
    .filter(
      (entity) =>
        entity.type === "Scene" && pointerId(entity.data.book) === book.id,
    )
    .sort((a, b) => a.id.localeCompare(b.id));

  const chapters: BookChapter[] = scenes.map((scene, index) => {
    const draft = text(scene, "draft");
    const sceneArtwork = sceneArtworksByScene.get(scene.id) ?? null;
    const artworkPublished =
      sceneArtwork !== null && publishedArtworkIds.has(sceneArtwork.id);

    return {
      scene,
      number: index + 1,
      title: scene.name,
      summary: text(scene, "summary"),
      narrativeBeat: text(scene, "narrative_beat"),
      emotionalBeat: text(scene, "emotional_beat"),
      draft,
      wordCount: countWords(draft),
      illustrationUrl: artworkPublished
        ? mediaUrl("artwork", sceneArtwork.id)
        : null,
      sceneArtworkId: sceneArtwork?.id ?? null,
    };
  });

  const totalWords = chapters.reduce((sum, c) => sum + c.wordCount, 0);
  const draftedChapterCount = chapters.filter((c) => c.wordCount > 0).length;
  const illustratedChapterCount = chapters.filter(
    (c) => c.illustrationUrl !== null,
  ).length;

  // -- Concepts: Book.educational_concepts holds lowercase names
  // ("subtraction"); resolve each against real Concept entities by
  // case-insensitive name match so the Learning panel can show the
  // governed kid_friendly_definition instead of a bare string.
  const conceptEntities = entities.filter((e) => e.type === "Concept");
  const concepts: BookConceptView[] = stringList(
    book.data.educational_concepts,
  ).map((key) => {
    const match =
      conceptEntities.find(
        (concept) => concept.name.toLowerCase() === key.toLowerCase(),
      ) ?? null;
    return {
      entity: match,
      key,
      name: match ? match.name : key,
      kidFriendlyDefinition: text(match, "kid_friendly_definition"),
      summary: text(match, "summary"),
    };
  });

  // -- Characters: Book.primary_characters plus every Scene
  // participant, deduped, primaries first.
  const characterIds: string[] = [];
  for (const id of stringList(book.data.primary_characters)) {
    if (!characterIds.includes(id)) characterIds.push(id);
  }
  for (const scene of scenes) {
    for (const id of stringList(scene.data.participants)) {
      if (!characterIds.includes(id)) characterIds.push(id);
    }
  }

  const entitiesById = new Map(entities.map((entity) => [entity.id, entity]));

  const characters: BookCharacterView[] = characterIds
    .map((id) => entitiesById.get(id))
    .filter((entity): entity is CanonEntity => Boolean(entity))
    .map((entity) => {
      const portraitArtwork = entities.find(
        (candidate) =>
          candidate.type === "Artwork" &&
          pointerId(candidate.data.character) === entity.id &&
          candidate.data.portrait_slot === true &&
          publishedArtworkIds.has(candidate.id),
      );

      return {
        entity,
        name: entity.name,
        title: text(entity, "title"),
        role: text(entity, "role"),
        portraitUrl: portraitArtwork
          ? mediaUrl("artwork", portraitArtwork.id)
          : null,
      };
    });

  // -- Related stories: other Books sharing a concept or a primary
  // character. Deterministic; first matching reason wins.
  const conceptKeys = new Set(
    stringList(book.data.educational_concepts).map((k) => k.toLowerCase()),
  );
  const primaryIds = new Set(stringList(book.data.primary_characters));

  const relatedBooks: RelatedBookView[] = entities
    .filter((entity) => entity.type === "Book" && entity.id !== book.id)
    .flatMap((candidate) => {
      const sharedConcept = stringList(
        candidate.data.educational_concepts,
      ).find((k) => conceptKeys.has(k.toLowerCase()));
      if (sharedConcept) {
        const pretty =
          sharedConcept.charAt(0).toUpperCase() + sharedConcept.slice(1);
        return [
          {
            entity: candidate,
            title: text(candidate, "title") || candidate.name,
            reason: `Also teaches ${pretty}`,
          },
        ];
      }

      const sharedCharacterId = stringList(
        candidate.data.primary_characters,
      ).find((id) => primaryIds.has(id));
      if (sharedCharacterId) {
        const character = entitiesById.get(sharedCharacterId);
        if (character) {
          return [
            {
              entity: candidate,
              title: text(candidate, "title") || candidate.name,
              reason: `Also stars ${character.name}`,
            },
          ];
        }
      }

      return [];
    });

  // -- Target age straight off the Book record.
  const ageRaw = book.data.target_age;
  let targetAge: { min: number; max: number } | null = null;
  if (ageRaw && typeof ageRaw === "object") {
    const min = (ageRaw as { min?: unknown }).min;
    const max = (ageRaw as { max?: unknown }).max;
    if (typeof min === "number" && typeof max === "number") {
      targetAge = { min, max };
    }
  }

  // -- Production tracks. Artwork works for both book shapes (per
  // chapter); Narration only exists on page-composed books, where
  // BookPage.narration points at a Narration record.
  const artworkTrack: ProductionTrack = {
    label: "Artwork",
    ready: illustratedChapterCount,
    total: chapters.length,
    detail: `${illustratedChapterCount} of ${chapters.length} chapters have a published illustration`,
  };

  const pageIds = stringList(book.data.page_ids);
  let narrationTrack: ProductionTrack | null = null;
  if (pageIds.length > 0) {
    let approved = 0;
    for (const pageId of pageIds) {
      const page = entitiesById.get(pageId);
      const narrationId = pointerId(page?.data.narration);
      const narration = narrationId ? entitiesById.get(narrationId) : null;
      if (narration && narration.data.approval_status === "approved") {
        approved += 1;
      }
    }
    narrationTrack = {
      label: "Narration",
      ready: approved,
      total: pageIds.length,
      detail: `${approved} of ${pageIds.length} pages have approved narration`,
    };
  }

  return {
    chapters,
    totalWords,
    readingMinutes: totalWords > 0 ? Math.ceil(totalWords / 150) : 0,
    draftedChapterCount,
    illustratedChapterCount,
    concepts,
    characters,
    relatedBooks,
    targetAge,
    coverUrl: chapters.find((c) => c.illustrationUrl)?.illustrationUrl ?? null,
    artworkTrack,
    narrationTrack,
  };
}
