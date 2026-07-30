import type { CanonEntity } from "../../api";
import { buildRecentActivity } from "../../studios/DashboardStudio/dashboardProfile";
import type { ActivityEntry } from "../../studios/DashboardStudio/dashboardProfile";
import { resolveBooks } from "../../studios/BookStudio/bookProfile";

/** Pure, side-effect-free helpers for v1.14.0 ("Unified Creative
 * Workspace"). Same "no new endpoint" discipline as every other
 * `*Profile.ts` module in this codebase (`navigatorProfile.ts`,
 * `dashboardProfile.ts`, `bookProfile.ts`) -- everything here is
 * derived from `entities` already loaded via `useStudio()` plus the
 * `dashboardProfile.buildRecentActivity()` this project already
 * ships (v1.10.0/v1.12.0), just re-scoped to whichever Book/Scene is
 * currently active rather than shown unfiltered.
 *
 * This module intentionally does NOT duplicate `navigatorProfile.ts`'s
 * `resolveSceneWorkspace()`/`buildBookTimeline()` -- the shared
 * `ProductionSidebar` and `DependencyPanel` components (v1.14.0) call
 * those directly. This module only adds what didn't already exist:
 * an activity feed that can be scoped to a workspace instead of shown
 * globally. */

/** Scopes `dashboardProfile.buildRecentActivity()`'s existing
 * classification/sorting logic to one Book (and, more tightly, one
 * Scene within it) instead of the whole Canon. Falls back to the
 * unfiltered global feed when no Book is in context -- the same
 * "nothing to show yet is a real state, not an edge case" posture
 * `ContextBanner`/`NavigatorPanel` (v1.13.0) already take. */
export function resolveActivityTimeline(
  entities: CanonEntity[],
  scope: { bookId?: string | null; sceneId?: string | null },
  limit = 8,
): ActivityEntry[] {
  if (!scope.bookId) {
    return buildRecentActivity(entities, limit);
  }

  const book = resolveBooks(entities).find((b) => b.id === scope.bookId);
  if (!book) {
    return buildRecentActivity(entities, limit);
  }

  // Every entity id this Book (or, if narrower, this one Scene within
  // it) actually touches -- reusing `bookProfile.resolveBooks()`'s
  // already-resolved Scene -> SceneArtwork -> ArtworkTake / BookPage
  // -> Narration walk rather than re-deriving it.
  const relevantIds = new Set<string>([book.id]);

  for (const page of book.pages) {
    const belongsToScope =
      !scope.sceneId || page.dependencies.scene?.id === scope.sceneId;
    if (!belongsToScope) continue;

    if (page.dependencies.scene) relevantIds.add(page.dependencies.scene.id);
    if (page.dependencies.artworkTake) relevantIds.add(page.dependencies.artworkTake.id);
    if (page.dependencies.narration) relevantIds.add(page.dependencies.narration.id);
  }

  // Unsliced pass so filtering afterward can't come back empty just
  // because this Book's own activity didn't make the global top 8.
  const all = buildRecentActivity(entities, entities.length);
  const scoped = all.filter((entry) => relevantIds.has(entry.id));

  return scoped.slice(0, limit);
}
