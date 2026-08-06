import type { CanonEntity } from "../api";

import type { WorkflowRecommendation, WorkflowResolver } from "./types";
import { registerWorkflowResolver } from "./types";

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

function hasPublishedPortrait(
  hero: CanonEntity,
  entities: CanonEntity[],
): boolean {
  const publishedArtworkIds = new Set<string>();
  for (const entity of entities) {
    if (entity.type !== "ArtworkTake" || entity.data.published !== true) continue;
    const artworkId = pointerId(entity.data.artwork);
    if (artworkId) publishedArtworkIds.add(artworkId);
  }
  return entities.some(
    (candidate) =>
      candidate.type === "Artwork" &&
      pointerId(candidate.data.character) === hero.id &&
      candidate.data.portrait_slot === true &&
      publishedArtworkIds.has(candidate.id),
  );
}

function hasVoice(hero: CanonEntity): boolean {
  const voice = hero.data.voice;
  if (voice && typeof voice === "object") {
    const line = (voice as { signature_line?: unknown }).signature_line;
    return typeof line === "string" && line.trim().length > 0;
  }
  return false;
}

function appearsInAnyScene(
  hero: CanonEntity,
  entities: CanonEntity[],
): boolean {
  return entities.some(
    (entity) =>
      entity.type === "Scene" &&
      stringList(entity, "participants").includes(hero.id),
  );
}

/** v4.29.0 -- Hero Forge deterministic ladder:
 *   1. no published portrait -> Create their portrait (Artwork
 *      Studio, hero preselected)
 *   2. not in any Scene -> Write their first story (Story Forge,
 *      hero preselected)
 *   3. complete -> Write their next story (always executable).
 * Voice deliberately stays a milestone, never the recommendation:
 * voice authoring lives inside Hero Forge itself, so a "next step"
 * deep-linking to the Studio the creator is already standing in
 * would be a click that performs nothing -- the same dead-end rule
 * that kept narration a milestone in v4.28.0. */
export function resolveHeroWorkflow(
  hero: CanonEntity,
  entities: CanonEntity[],
): WorkflowRecommendation {
  const portrait = hasPublishedPortrait(hero, entities);
  const voice = hasVoice(hero);
  const inStory = appearsInAnyScene(hero, entities);

  const milestones = [
    {
      label: "Portrait published",
      done: portrait,
      detail: portrait ? "live" : "none yet",
    },
    {
      label: "Voice authored",
      done: voice,
      detail: voice ? "signature line on file" : "no voice block",
    },
    {
      label: "Appears in a story",
      done: inStory,
      detail: inStory ? "yes" : "not yet",
    },
  ];

  if (!portrait) {
    return {
      actionId: "hero.portrait",
      title: `Create ${hero.name}'s portrait`,
      reason: "No published portrait exists for this hero.",
      milestones,
      deepLink: { section: "artwork", entityId: hero.id },
    };
  }

  if (!inStory) {
    return {
      actionId: "hero.first-story",
      title: `Write ${hero.name}'s first story`,
      reason: "This hero appears in no Scene yet.",
      milestones,
      deepLink: { section: "stories", entityId: hero.id },
    };
  }

  return {
    actionId: "hero.next-story",
    title: `Write ${hero.name}'s next story`,
    reason: "Portrait published and already starring in a story.",
    milestones,
    deepLink: { section: "stories", entityId: hero.id },
    complete: true,
  };
}

export const heroWorkflowResolver: WorkflowResolver = {
  id: "hero",
  supports: (entity) => entity.type === "Character",
  resolve: resolveHeroWorkflow,
};

registerWorkflowResolver(heroWorkflowResolver);
