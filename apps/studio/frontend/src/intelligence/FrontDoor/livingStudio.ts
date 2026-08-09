import type { CanonEntity } from "../../api";
import { mediaUrl } from "../../api/media";
import type { WorkInProgress } from "../../workflow";
import {
  buildUniverseStatistics,
  buildRecentArtworkGallery,
  buildCharacterCarousel,
  resolveHeroArtwork,
} from "../../studios/DashboardStudio/dashboardProfile";
import type { StatTile, GalleryItem, CarouselCharacter } from "../../studios/DashboardStudio/dashboardProfile";

/**
 * v7.9.0 -- "Living Creative Studio". The user's own framing: "Google
 * says 'Search.' Numeria should say 'Come in. Let's create something
 * beautiful together.'" The ask is atmosphere, not new data --
 * "Remove interface. Add wonder." This module supplies exactly the
 * real signals the redesigned FrontDoor needs (a time-of-day period,
 * the active production's real artwork, a handful of real recently
 * published pieces, a few real character portraits, a few real
 * aggregate counts) and nothing invented: no fabricated illustration
 * assets, no pinned-sketch/coffee-mug/pencil imagery (this Canon has
 * no such asset category), no ambient sound (explicitly "Future" in
 * the source vision doc).
 *
 * Every function here is a pure read over data `FrontDoor.tsx`
 * already has in memory (`entities`, `WorkInProgress[]`) or a direct
 * call into `dashboardProfile.ts`'s already-shipped (v1.10.0-v1.12.0)
 * Universe Statistics / Recent Artwork Gallery / Character Carousel /
 * Hero Artwork resolvers -- the exact same real aggregates the
 * Dashboard already shows, reused rather than recomputed a second,
 * possibly-disagreeing way. See docs/architecture/
 * LIVING_CREATIVE_STUDIO.md's Declined section for what a full
 * "Pixar story room" build-out would require that this Canon doesn't
 * yet have real content for.
 */

export type StudioTimeOfDay = "morning" | "afternoon" | "evening" | "night";

/** The creator's own local clock -- a real signal, never a guess.
 * Boundaries chosen to read naturally rather than to a strict
 * astronomical definition: a 7pm dinner-hour visit should still feel
 * like "evening," not "afternoon." */
export function resolveTimeOfDay(date: Date = new Date()): StudioTimeOfDay {
  const hour = date.getHours();
  if (hour >= 5 && hour < 12) return "morning";
  if (hour >= 12 && hour < 17) return "afternoon";
  if (hour >= 17 && hour < 21) return "evening";
  return "night";
}

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

/** Mirrors `heroWorkflow.ts`'s own private `hasPublishedPortrait()`
 * bar (`portrait_slot: true` + a published `ArtworkTake`) exactly,
 * but returns the real Artwork id instead of a boolean -- the one
 * extra piece of information the Hero Moment needs that the workflow
 * engine's own boolean milestone doesn't carry. Never a second,
 * looser definition of "has a portrait." */
function resolveHeroPortraitArtworkId(hero: CanonEntity, entities: CanonEntity[]): string | null {
  const publishedArtworkIds = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake" || entity.data.published !== true) continue;
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) publishedArtworkIds.add(artworkId);
  }
  const portrait = entities.find(
    (candidate) =>
      candidate.type === "Artwork" &&
      pointerId(candidate.data.character) === hero.id &&
      candidate.data.portrait_slot === true &&
      publishedArtworkIds.has(candidate.id),
  );
  return portrait ? portrait.id : null;
}

export interface StudioHeroMoment {
  imageUrl: string;
  alt: string;
}

/** "Vector? Show Vector. Detective Derivative? Show Detective." The
 * active production's own real published art -- a Character's
 * approved portrait-slot Artwork, or a Book's most recently published
 * scene illustration (`resolveHeroArtwork`, already shipped for the
 * Dashboard's own hero image). `null` -- not a placeholder -- when
 * the active production has no real published art yet, since a
 * fabricated hero image would be exactly the kind of invented visual
 * this release's own discipline declines. */
export function resolveStudioHeroMoment(
  topItem: WorkInProgress | null,
  entities: CanonEntity[],
): StudioHeroMoment | null {
  if (!topItem) return null;
  if (topItem.kind === "hero") {
    const artworkId = resolveHeroPortraitArtworkId(topItem.entity, entities);
    return artworkId
      ? { imageUrl: mediaUrl("artwork", artworkId), alt: `${topItem.entity.name}` }
      : null;
  }
  if (topItem.kind === "book") {
    const art = resolveHeroArtwork(topItem.entity, entities);
    return art ? { imageUrl: mediaUrl("artwork-take", art.takeId), alt: art.sceneName } : null;
  }
  return null;
}

export interface BookshelfEntry {
  id: string;
  title: string;
  complete: boolean;
  stageLabel: string;
  item: WorkInProgress;
}

/** "Completed productions become books... Each feels like something
 * that exists." Every real Book already in `WorkInProgress[]`
 * (`resolveDraftInventory`, computed once in `FrontDoor.tsx` and
 * passed in here -- never a second inventory scan), narrowed to the
 * book kind and re-sorted finished-last so an in-progress shelf reads
 * top-to-bottom as "what's still being written" before "what's
 * done," matching the vision doc's own "closest to publication
 * first" instinct. */
export function buildBookshelf(inventory: WorkInProgress[]): BookshelfEntry[] {
  return inventory
    .filter((item) => item.kind === "book")
    .map((item) => ({
      id: item.entity.id,
      title: item.title,
      complete: item.complete,
      stageLabel: item.stageLabel,
      item,
    }))
    .sort((a, b) => Number(a.complete) - Number(b.complete));
}

export interface StudioStatTile {
  key: string;
  label: string;
  count: number;
}

/** "Universe Window... Not spreadsheets." A deliberately short list
 * (Google-simple, not a dashboard) pulled from `buildUniverseStatistics`
 * -- already the real, compiler-agreeing counts the Dashboard's own
 * Universe Statistics section shows. `stories` is dropped here since
 * `dashboardProfile.ts`'s own docstring documents it as counting the
 * same Book entities `books` already counts -- showing both on a
 * page this compact would silently double-count the same real number
 * under two different labels. */
export function buildStudioUniverseWindow(entities: CanonEntity[]): StudioStatTile[] {
  const tiles = buildUniverseStatistics(entities);
  const wanted = new Set(["characters", "books", "illustrations", "animations"]);
  return tiles
    .filter((tile: StatTile) => wanted.has(tile.key))
    .map((tile) => ({ key: tile.key, label: tile.label, count: tile.count }));
}

export interface StudioArtworkFrame {
  id: string;
  imageUrl: string;
  label: string;
}

/** "Every visit should quietly showcase existing artwork... These
 * slowly fade every 20-30 seconds." Reuses `buildRecentArtworkGallery`
 * verbatim (already real, already sorted newest-first) -- only
 * Published/Approved pieces are shown here (a Draft or Rejected take
 * isn't something the creator has actually finished yet, so it
 * doesn't belong in an ambient "look what you've made" carousel). */
export function buildStudioArtworkCarousel(entities: CanonEntity[], limit = 6): StudioArtworkFrame[] {
  return buildRecentArtworkGallery(entities, limit * 3)
    .filter((item: GalleryItem) => item.status === "Published" || item.status === "Approved")
    .slice(0, limit)
    .map((item) => ({
      id: item.takeId,
      imageUrl: mediaUrl("artwork-take", item.takeId),
      label: item.artworkName,
    }));
}

export interface StudioCastMember {
  id: string;
  name: string;
  imageUrl: string;
}

/** "Characters quietly inhabit the studio... None are interactive.
 * They simply make the world feel alive." Reuses
 * `buildCharacterCarousel` (already real portrait resolution) and
 * keeps only characters with a real published portrait -- a
 * placeholder silhouette standing in the studio would read as a
 * bug, not atmosphere. */
export function buildStudioCast(entities: CanonEntity[], limit = 5): StudioCastMember[] {
  return buildCharacterCarousel(entities)
    .filter((c: CarouselCharacter): c is CarouselCharacter & { portraitTakeId: string } =>
      Boolean(c.portraitTakeId),
    )
    .slice(0, limit)
    .map((c) => ({ id: c.characterId, name: c.name, imageUrl: mediaUrl("artwork-take", c.portraitTakeId) }));
}
