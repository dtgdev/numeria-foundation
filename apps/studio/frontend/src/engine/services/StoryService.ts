import { canonService } from "./CanonService";

/** v0.63.0 -- "Story Cinematics": before this fix, `list()`/`search()`
 * only matched `type === "Story"` or `"Scene"` -- but 0 real `Story`
 * entities exist anywhere in the Canon (`knowledge/stories/` is
 * empty). Real book-length adventures live under `knowledge/books/`
 * as `type: Book` (4 real entries), so Story Studio's library was
 * never actually reachable at the book level, only at the scene
 * level -- the Hero Image / Story Timeline / Story Atmosphere
 * feature this file supports is fundamentally about a *Book*, so
 * `"Book"` is added here rather than treated as a separate concern. */
export const storyService = {
  async list() {
    const entities =
      await canonService.list();

    return entities.filter(
      (entity) =>
        entity.type === "Book" ||
        entity.type === "Story" ||
        entity.type === "Scene",
    );
  },

  get: (id: string) =>
    canonService.get(id),

  async search(value: string) {
    const entities =
      await canonService.search(value);

    return entities.filter(
      (entity) =>
        entity.type === "Book" ||
        entity.type === "Story" ||
        entity.type === "Scene",
    );
  },

  relationships: (id: string) =>
    canonService.relationships(id),
};
