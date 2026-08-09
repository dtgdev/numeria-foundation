/** Derives Book/Production view models from the entity graph
 * `useStudio()` already loads -- the same "no new read endpoint, the
 * graph already has it" convention every prior Studio's own
 * `*Profile.ts` helper follows (see `bookProfile.ts`, `animationProfile.ts`).
 */

import type { CanonEntity } from "../../api";

function readText(entity: CanonEntity | null | undefined, key: string): string {
  if (!entity) return "";
  const value = entity.data[key];
  return typeof value === "string" ? value : "";
}

function readPointerId(value: unknown): string {
  if (value && typeof value === "object" && "id" in value) {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" ? id : "";
  }
  return "";
}

export interface BookOption {
  id: string;
  title: string;
}

export interface ProductionOption {
  id: string;
  name: string;
  bookId: string;
}

export function resolveBooks(entities: CanonEntity[]): BookOption[] {
  return entities
    .filter((entity) => entity.type === "Book")
    .map((entity) => ({
      id: entity.id,
      title: readText(entity, "title") || entity.name || entity.id,
    }))
    .sort((a, b) => a.title.localeCompare(b.title));
}

export function resolveProductions(
  entities: CanonEntity[],
  bookId: string,
): ProductionOption[] {
  return entities
    .filter((entity) => entity.type === "Production")
    .filter((entity) => readPointerId(entity.data.book) === bookId)
    .map((entity) => ({
      id: entity.id,
      name: readText(entity, "name") || entity.name || entity.id,
      bookId,
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

/** v5.4.1 -- "Context-Preserving Production Handoff". The single
 * deterministic Production a Book's "Prepare to Publish" hand-off
 * should resolve to. Real Canon data briefly carried two Production
 * entities for the same Book (a hand-authoring duplicate); the fix
 * for that is removing the duplicate at the Canon layer, not
 * guessing here -- but this resolver still picks the lowest-id
 * (oldest, most-likely-original) match rather than relying on
 * `resolveProductions()`'s name-sort order, so a future duplicate
 * can never make the hand-off land on a different Production than
 * last time purely because of alphabetical tie-breaking. */
export function resolveProductionForBook(
  entities: CanonEntity[],
  bookId: string,
): ProductionOption | null {
  const matches = [...resolveProductions(entities, bookId)].sort((a, b) =>
    a.id.localeCompare(b.id),
  );
  return matches[0] ?? null;
}

/** v5.4.1. The inverse lookup Production Studio's Book selector needs
 * to resync itself when an incoming `activeProductionId` (set by
 * Book Studio's Continue Creating -> Prepare to Publish hand-off, or
 * restored from the `numeria-studio.activeProductionId` localStorage
 * key) belongs to a Book other than whichever one the selector
 * currently shows -- without this, Production Studio can only ever
 * search for the incoming Production inside whichever Book's list
 * `selectedBookId` already happened to be scoped to. */
export function resolveBookIdForProduction(
  entities: CanonEntity[],
  productionId: string | null,
): string | null {
  if (!productionId) return null;
  const production = entities.find(
    (entity) => entity.type === "Production" && entity.id === productionId,
  );
  if (!production) return null;
  return readPointerId(production.data.book) || null;
}
