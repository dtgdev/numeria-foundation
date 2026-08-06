import type { CanonEntity } from "../api";

import type { WorkflowRecommendation } from "./types";

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

/** v4.29.0 -- Artwork Studio's deterministic ladder. Unlike the Book
 * and Hero resolvers this one is *surface-scoped*, not entity-scoped:
 * the art department's next step is a property of the whole Canon
 * ("which record needs pixels next"), so it takes the entity list
 * directly rather than registering in the per-entity registry (the
 * documented second resolver shape).
 *
 *   1. an Artwork record with no published take -> focus it (local
 *      action: the Browse detail view holds that record's own
 *      generate/approve/publish controls)
 *   2. everything published -> Animation Studio (deep link).
 *
 * Ordering is by entity id, so identical Canon state always focuses
 * the identical record. */
export function resolveArtworkStudioWorkflow(
  entities: CanonEntity[],
): WorkflowRecommendation {
  const publishedArtworkIds = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake" || entity.data.published !== true) continue;
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) publishedArtworkIds.add(artworkId);
  }

  const artworks = entities
    .filter((entity) => entity.type === "Artwork")
    .sort((a, b) => a.id.localeCompare(b.id));

  const published = artworks.filter((a) => publishedArtworkIds.has(a.id));
  const unpublished = artworks.filter((a) => !publishedArtworkIds.has(a.id));

  const milestones = [
    {
      label: "Artwork records",
      done: artworks.length > 0,
      detail: String(artworks.length),
    },
    {
      label: "Published artwork",
      done: artworks.length > 0 && unpublished.length === 0,
      detail: `${published.length}/${artworks.length}`,
    },
  ];

  if (unpublished.length > 0) {
    const next = unpublished[0];
    return {
      actionId: "artwork.publish",
      title: `Publish artwork -- ${next.name}`,
      reason: `${unpublished.length} of ${artworks.length} Artwork records have no published take.`,
      milestones,
      // Local action: the hosting view focuses this record; its
      // detail panel carries the real generate/approve/publish
      // controls. `deepLink.entityId` doubles as the focus target.
      deepLink: { section: "artwork", entityId: next.id },
    };
  }

  return {
    actionId: "artwork.animate",
    title: "Open Animation Studio",
    reason:
      artworks.length > 0
        ? `All ${artworks.length} Artwork records have published takes.`
        : "No Artwork records exist yet -- generate the first from the Generate tab.",
    milestones,
    deepLink: { section: "animation" },
    complete: artworks.length > 0,
  };
}
