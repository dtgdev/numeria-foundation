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
  /** v0.73.0 -- "Narrated Reel". This Narration's read-along
   * VoiceLine, reached via the same `MAY_HAVE_VOICE_LINE`
   * (Narration -> VoiceLine) pointer `generate_narration_take()`
   * resolves server-side -- `null` when no narration voice line has
   * been authored for this scene at all (a printed book doesn't
   * need one; `MAY_HAVE_VOICE_LINE` is optional by design). */
  narrationVoiceLine: CanonEntity | null;
  /** The narration VoiceLine's one published VoiceTake, when it has
   * one -- resolved by scanning `VoiceTake.voice_line.id`, the exact
   * same "no denormalized pointer, resolve by scanning" convention
   * `media_service.py`'s own `_resolve_voice_line` already uses
   * server-side (unlike `SceneArtwork.published_take`, a narration
   * VoiceLine never gets a copied-up pointer written onto it -- see
   * `generate_narration_take()`'s own docstring). `null` means
   * either no take has been generated yet, or one has but none is
   * published. */
  voiceTake: CanonEntity | null;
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

function readPointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }

  return null;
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
  // v0.73.0 -- "Narrated Reel": narration VoiceLines and their
  // published VoiceTakes, indexed once up front rather than
  // re-scanning all entities per scene (same shape
  // `sceneArtworksByScene` already uses in `bookProfile.ts`).
  const narrationVoiceLinesByNarration = new Map<string, CanonEntity>();
  for (const entity of entities) {
    if (entity.type !== "VoiceLine") continue;
    const narrationId = readPointerId(entity.data.narration);
    if (narrationId) narrationVoiceLinesByNarration.set(narrationId, entity);
  }

  const publishedVoiceTakesByLine = new Map<string, CanonEntity>();
  for (const entity of entities) {
    if (entity.type !== "VoiceTake" || !entity.data.published) continue;
    const lineId = readPointerId(entity.data.voice_line);
    if (lineId) publishedVoiceTakesByLine.set(lineId, entity);
  }

  return resolveBooks(entities)
    .filter((book) => book.pages.length > 0)
    .map((book) => ({
      ...book,
      scenes: book.pages.map((page) => {
        const scene = page.dependencies.scene;
        const narration = page.dependencies.narration;

        const narrationVoiceLine = narration
          ? narrationVoiceLinesByNarration.get(narration.id) ?? null
          : null;

        const voiceTake = narrationVoiceLine
          ? publishedVoiceTakesByLine.get(narrationVoiceLine.id) ?? null
          : null;

        return {
          page,
          scene,
          atmosphere: readAtmosphere(scene),
          narrativeBeat: readNarrativeBeat(scene),
          narrationVoiceLine,
          voiceTake,
        };
      }),
    }));
}

export function readNarrationText(page: BookPageView): string {
  const narration = page.dependencies.narration;
  const value = narration?.data.text;
  return typeof value === "string" && value.trim() ? value.trim() : "";
}
