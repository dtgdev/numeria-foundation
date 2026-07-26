import type { CanonEntity } from "../../api";

import {
  readSceneAtmosphere,
  type SceneAtmosphere,
} from "../StoryStudio/storyProfile";

import {
  resolveBooks,
  type BookPageView,
  type BookView,
} from "../BookStudio/bookProfile";

/** Pure, side-effect-free helpers for v0.72.0 ("Story Visualization").
 *
 * Deliberately thin: every real fact Timeline/Graph/Play mode need
 * already exists somewhere else in the Canon-derived client graph --
 * `resolveBooks()` (Book Studio, v0.71.0) already walks
 * Book -> BookPage -> Scene/SceneArtwork/ArtworkTake/Narration/Layout
 * and computes per-page `ready`/`issues`, and `readSceneAtmosphere()`
 * (Story Studio, v0.63.0) already parses a Scene's `atmosphere:`
 * block. Story Visualization re-exports/re-derives from both instead
 * of re-walking the entity graph a third way -- "no new duplicate
 * story data" is satisfied by construction, not by convention: there
 * is no new Canon content and no new resolution logic here, only a
 * reel-shaped view over the two resolvers that already exist.
 */

export interface ReelScene {
  page: BookPageView;
  /** The BookPage's resolved Scene, when it exists -- convenience
   * accessor, same object `page.dependencies.scene` already holds. */
  scene: CanonEntity | null;
  atmosphere: SceneAtmosphere | null;
  narrativeBeat: string;
}

export interface ReelBook extends BookView {
  scenes: ReelScene[];
}

function readNarrativeBeat(scene: CanonEntity | null): string {
  if (!scene) return "";
  const value = scene.data.narrative_beat;
  return typeof value === "string" ? value.trim() : "";
}

function readAtmosphere(scene: CanonEntity | null): SceneAtmosphere | null {
  return scene ? readSceneAtmosphere(scene) : null;
}

/** Every Book with at least one composed page, in the same order
 * `resolveBooks()` returns them, each page decorated with its
 * Scene's atmosphere/narrative-beat for Play mode's caption overlay
 * and Graph mode's tooltip. Books with zero pages (nothing composed
 * yet) are dropped here -- unlike Book Studio, which deliberately
 * keeps them visible as "not composed yet," Story Visualization has
 * nothing to play/graph/timeline for an empty book, so hiding it is
 * the honest empty state instead of an always-broken picker entry. */
export function resolveReels(entities: CanonEntity[]): ReelBook[] {
  return resolveBooks(entities)
    .filter((book) => book.pages.length > 0)
    .map((book) => ({
      ...book,
      scenes: book.pages.map((page) => {
        const scene = page.dependencies.scene;

        return {
          page,
          scene,
          atmosphere: readAtmosphere(scene),
          narrativeBeat: readNarrativeBeat(scene),
        };
      }),
    }));
}

export function readNarrationText(page: BookPageView): string {
  const narration = page.dependencies.narration;
  const value = narration?.data.text;
  return typeof value === "string" && value.trim() ? value.trim() : "";
}
