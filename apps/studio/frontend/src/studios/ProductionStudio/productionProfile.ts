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
