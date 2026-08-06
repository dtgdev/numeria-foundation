import type { CanonEntity } from "../api";

import { resolveBookWorkflow } from "./bookWorkflow";
import { resolveHeroWorkflow } from "./heroWorkflow";
import type { WorkflowDeepLink } from "./types";

/** v4.30.0 -- "Creative Draft Manager". The Workflow Engine answers
 * "what should I do next?"; this inventory answers "what was I
 * working on?" -- every unfinished creative asset the Canon can
 * honestly identify, each with the engine's own deterministic next
 * step as its Continue action. Same honest-data contract as the rest
 * of `src/workflow/`:
 *
 *  - No timestamps exist on Canon entities, so there is no
 *    "last edited 2 hours ago" -- items order by kind, then id
 *    (creation order, the one real recency signal).
 *  - Story Visions and unapproved Blueprints are NOT persisted
 *    anywhere (nothing writes them before Approve & Publish -- a
 *    constraint `resolveDrafts()` has documented since v4.14.0), so
 *    they cannot be listed. What exists in Canon is what appears.
 */

export type WorkKind = "book" | "hero" | "artwork" | "voice";

export interface WorkInProgress {
  entity: CanonEntity;
  kind: WorkKind;
  title: string;
  /** Real supporting line (hero name, character, stage detail). */
  subtitle: string;
  /** The engine's recommendation title -- the item's current stage
   * expressed as its next step ("Illustrate Chapter 3"). */
  stageLabel: string;
  /** The structural reason behind the stage. */
  reason: string;
  /** Where Continue goes (v1.9.2 selectEntity + setActiveSection). */
  deepLink: WorkflowDeepLink;
  /** True when the engine says everything is done -- surfaced under
   * "Finished" rather than hidden, so published work stays
   * discoverable (the exact gap that motivated this release: a
   * CANON book that no landing card happened to feature). */
  complete: boolean;
}

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function heroNamesForBook(
  book: CanonEntity,
  entitiesById: Map<string, CanonEntity>,
): string {
  const ids = Array.isArray(book.data.primary_characters)
    ? (book.data.primary_characters as unknown[]).filter(
        (id): id is string => typeof id === "string",
      )
    : [];
  return ids
    .map((id) => entitiesById.get(id)?.name)
    .filter((name): name is string => Boolean(name))
    .join(" & ");
}

/** Every unfinished (and finished -- flagged, never hidden) creative
 * asset, deterministically ordered: books, heroes, artwork, voice;
 * within a kind by entity id. */
export function resolveDraftInventory(
  entities: CanonEntity[],
): WorkInProgress[] {
  const entitiesById = new Map(entities.map((e) => [e.id, e]));
  const items: WorkInProgress[] = [];

  // -- Books: every Book, staged by the engine. Complete books are
  // included with complete=true (discoverable, sorted last).
  const books = entities
    .filter((e) => e.type === "Book")
    .sort((a, b) => a.id.localeCompare(b.id));
  for (const book of books) {
    const rec = resolveBookWorkflow(book, entities);
    const title =
      typeof book.data.title === "string" && book.data.title.trim()
        ? book.data.title.trim()
        : book.name;
    items.push({
      entity: book,
      kind: "book",
      title,
      subtitle: heroNamesForBook(book, entitiesById) || "Story",
      stageLabel: rec.title,
      reason: rec.reason,
      // Write goes to Story Forge; compile/read (local actions in
      // Book Studio) send the creator to Book Studio with the book
      // selected -- the What's Next card there carries the one-click
      // action itself.
      deepLink: rec.deepLink ?? { section: "books", entityId: book.id },
      complete: rec.complete === true,
    });
  }

  // -- Heroes: only those the engine considers unfinished (missing
  // portrait or never in a story). Finished heroes are the Character
  // Library's job, not a draft.
  const heroes = entities
    .filter((e) => e.type === "Character")
    .sort((a, b) => a.id.localeCompare(b.id));
  for (const hero of heroes) {
    const rec = resolveHeroWorkflow(hero, entities);
    if (rec.complete) continue;
    items.push({
      entity: hero,
      kind: "hero",
      title: hero.name,
      subtitle:
        typeof hero.data.role === "string" ? (hero.data.role as string) : "Hero",
      stageLabel: rec.title,
      reason: rec.reason,
      deepLink: rec.deepLink ?? { section: "characters", entityId: hero.id },
      complete: false,
    });
  }

  // -- Artwork: records with no published take (real pixels pending).
  const publishedArtworkIds = new Set<string>();
  for (const e of entities) {
    if (e.type !== "ArtworkTake" || e.data.published !== true) continue;
    const artworkId = pointerId(e.data.artwork);
    if (artworkId) publishedArtworkIds.add(artworkId);
  }
  const artworks = entities
    .filter((e) => e.type === "Artwork" && !publishedArtworkIds.has(e.id))
    .sort((a, b) => a.id.localeCompare(b.id));
  for (const artwork of artworks) {
    const characterId = pointerId(artwork.data.character);
    const character = characterId ? entitiesById.get(characterId) : null;
    items.push({
      entity: artwork,
      kind: "artwork",
      title: artwork.name,
      subtitle: character?.name ?? "Artwork record",
      stageLabel: "Publish a take",
      reason: "No published ArtworkTake exists for this record.",
      deepLink: { section: "artwork", entityId: artwork.id },
      complete: false,
    });
  }

  // -- Voice: takes still in draft (neither approved nor rejected),
  // resolved through VoiceTake -> voice_line -> character so Continue
  // lands in Hero Forge where the voice review panel lives. Takes
  // whose chain doesn't resolve are skipped rather than given a
  // dead-end button (the v4.28.0 rule).
  const voiceTakes = entities
    .filter(
      (e) => e.type === "VoiceTake" && e.data.approval_status === "draft",
    )
    .sort((a, b) => a.id.localeCompare(b.id));
  for (const take of voiceTakes) {
    const lineId = pointerId(take.data.voice_line);
    const line = lineId ? entitiesById.get(lineId) : null;
    const characterId = line ? pointerId(line.data.character) : null;
    const character = characterId ? entitiesById.get(characterId) : null;
    if (!character) continue;
    items.push({
      entity: take,
      kind: "voice",
      title: take.name,
      subtitle: character.name,
      stageLabel: "Review this voice take",
      reason: "The take is still in draft -- neither approved nor rejected.",
      deepLink: { section: "characters", entityId: character.id },
      complete: false,
    });
  }

  return items;
}
