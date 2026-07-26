import type { CanonEntity } from "../../api";

/** Pure, side-effect-free helpers for v0.71.0 ("Book Studio").
 *
 * Entirely frontend-only, entirely derived from the same
 * `entities: CanonEntity[]` StudioContext already loads once for the
 * whole app -- no new network call needed to answer "what does this
 * page resolve to, and is it complete", the same reasoning
 * `artworkProfile.ts` already established for Artwork Studio.
 *
 * Book -> BookPage resolution walks `Book.page_ids` (an ordered list
 * of plain BookPage id strings, not `{id: ...}` pointers -- the one
 * field shape in this chain that isn't a pointer object, since it's
 * an *ordered list*, not a single reference). Every other hop below
 * (`BookPage.scene`/`.layout`/`.narration`, `SceneArtwork.scene`/
 * `.published_take`) is the same `{id: ...}` embedded-pointer shape
 * every other Canon entity in this Foundation already uses -- see
 * `docs/architecture/BOOK_COMPOSITION_PIPELINE.md`'s "Canon
 * resolution" section for the authoritative version of this same
 * walk, done server-side by `numeria_forge.books.resolve_book()`
 * against the formal relationship graph rather than these embedded
 * pointers. Both walks reach the same data for well-formed content;
 * this one exists purely so Book Studio's read-only view needs no
 * network round trip to render.
 */

export interface BookPageDependencyStatus {
  scene: CanonEntity | null;
  sceneArtwork: CanonEntity | null;
  artworkTake: CanonEntity | null;
  narration: CanonEntity | null;
  layout: CanonEntity | null;
  /** Human-readable reasons this page isn't ready to compile yet --
   * empty when every dependency resolves cleanly. */
  issues: string[];
}

export interface BookPageView {
  entity: CanonEntity;
  id: string;
  pageNumber: number;
  title: string;
  dependencies: BookPageDependencyStatus;
  ready: boolean;
}

export interface BookView {
  entity: CanonEntity;
  id: string;
  title: string;
  series: string;
  summary: string;
  pageIds: string[];
  pages: BookPageView[];
}

function readPointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }

  return null;
}

function readText(entity: CanonEntity | null | undefined, key: string): string {
  if (!entity) return "";
  const value = entity.data[key];
  return typeof value === "string" && value.trim() ? value.trim() : "";
}

/** Every Book entity in the Canon -- including the ones with no
 * `page_ids` yet, so Book Studio can show "not composed yet" rather
 * than hiding them entirely. */
export function resolveBooks(entities: CanonEntity[]): BookView[] {
  const entitiesById = new Map(entities.map((entity) => [entity.id, entity]));

  const sceneArtworksByScene = new Map<string, CanonEntity>();
  for (const entity of entities) {
    if (entity.type !== "SceneArtwork") continue;
    const sceneId = readPointerId(entity.data.scene);
    if (sceneId) sceneArtworksByScene.set(sceneId, entity);
  }

  return entities
    .filter((entity) => entity.type === "Book")
    .map((entity) => {
      const pageIdsRaw = entity.data.page_ids;
      const pageIds = Array.isArray(pageIdsRaw)
        ? pageIdsRaw.filter((id): id is string => typeof id === "string")
        : [];

      const pages: BookPageView[] = pageIds.map((pageId) => {
        const pageEntity = entitiesById.get(pageId) ?? null;

        const sceneId = readPointerId(pageEntity?.data.scene);
        const scene = sceneId ? entitiesById.get(sceneId) ?? null : null;

        const layoutId = readPointerId(pageEntity?.data.layout);
        const layout = layoutId ? entitiesById.get(layoutId) ?? null : null;

        const narrationId = readPointerId(pageEntity?.data.narration);
        const narration = narrationId
          ? entitiesById.get(narrationId) ?? null
          : null;

        const sceneArtwork = scene
          ? sceneArtworksByScene.get(scene.id) ?? null
          : null;

        const takeId = readPointerId(sceneArtwork?.data.published_take);
        const artworkTake = takeId ? entitiesById.get(takeId) ?? null : null;

        const issues: string[] = [];

        if (!pageEntity) issues.push(`BookPage '${pageId}' not found.`);
        if (!scene) issues.push("No Scene resolved.");
        if (!layout) issues.push("No PageLayout resolved.");
        if (!narration) {
          issues.push("No Narration resolved.");
        } else if (narration.data.approval_status !== "approved") {
          issues.push(
            `Narration is '${narration.data.approval_status ?? "unknown"}', not approved.`,
          );
        }
        if (!sceneArtwork) {
          issues.push("Scene has no SceneArtwork requirement.");
        } else if (!artworkTake) {
          issues.push("SceneArtwork has no published take yet.");
        } else {
          if (!artworkTake.data.published) {
            issues.push("ArtworkTake is not published.");
          }
          if (artworkTake.data.approval_status !== "approved") {
            issues.push(
              `ArtworkTake is '${artworkTake.data.approval_status ?? "unknown"}', not approved.`,
            );
          }
        }

        return {
          entity: pageEntity ?? entity,
          id: pageId,
          pageNumber:
            typeof pageEntity?.data.page_number === "number"
              ? (pageEntity.data.page_number as number)
              : pageIds.indexOf(pageId) + 1,
          title: scene ? scene.name : pageId,
          dependencies: { scene, sceneArtwork, artworkTake, narration, layout, issues },
          ready: issues.length === 0,
        };
      });

      return {
        entity,
        id: entity.id,
        title: readText(entity, "title") || entity.name,
        series: readText(entity, "series"),
        summary: readText(entity, "summary"),
        pageIds,
        pages: pages.sort((a, b) => a.pageNumber - b.pageNumber),
      };
    });
}

export function readLayoutTemplate(layout: CanonEntity | null): string {
  return readText(layout, "template");
}

export interface LayoutRegion {
  x: number;
  y: number;
  width: number;
  height: number;
}

export function readLayoutRegions(
  layout: CanonEntity | null,
): { artwork: LayoutRegion | null; narration: LayoutRegion | null } {
  const regions = layout?.data.regions as
    | Record<string, Partial<LayoutRegion>>
    | undefined;

  function readRegion(name: string): LayoutRegion | null {
    const region = regions?.[name];
    if (
      !region ||
      typeof region.x !== "number" ||
      typeof region.y !== "number" ||
      typeof region.width !== "number" ||
      typeof region.height !== "number"
    ) {
      return null;
    }
    return {
      x: region.x,
      y: region.y,
      width: region.width,
      height: region.height,
    };
  }

  return { artwork: readRegion("artwork"), narration: readRegion("narration") };
}
