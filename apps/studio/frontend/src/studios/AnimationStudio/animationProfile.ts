/** Derives Reel/AnimationDirection view models from the entity graph
 * `useStudio()` already loads -- the same "no new read endpoint,
 * the graph already has it" convention every prior Studio's own
 * `*Profile.ts` helper follows (see `bookProfile.ts`, `storyProfile.ts`).
 */

import type { CanonEntity } from "../../api";
import type {
  CameraPlanEntry,
  CaptionSettings,
  ExportDefaults,
  MusicSettings,
  TitleCardSettings,
  TransitionPlanEntry,
} from "../../api/animationStudio";

export interface ReelOption {
  id: string;
  name: string;
  bookId: string;
}

// Reuses the exact request-body field types `api/animationStudio.ts`
// already defines (each optional field typed `T | null | undefined`)
// so a value read from the entity graph and a value about to be PATCHed
// back are the same type -- no separate, structurally-similar-but-
// incompatible shape to keep in sync by hand.
export interface AnimationDirectionView {
  id: string;
  name: string;
  reelId: string;
  camera_plan: CameraPlanEntry[];
  transition_plan: TransitionPlanEntry[];
  caption: CaptionSettings;
  music: MusicSettings;
  title_cards: TitleCardSettings;
  export_defaults: ExportDefaults;
}

export function resolveReels(entities: CanonEntity[]): ReelOption[] {
  return entities
    .filter((entity) => entity.type === "Reel")
    .map((entity) => ({
      id: entity.id,
      name: entity.name,
      bookId: String((entity.data.book as { id?: string } | undefined)?.id ?? ""),
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

export function resolveAnimationDirections(
  entities: CanonEntity[],
  reelId: string,
): AnimationDirectionView[] {
  return entities
    .filter((entity) => entity.type === "AnimationDirection")
    .filter(
      (entity) =>
        String((entity.data.reel as { id?: string } | undefined)?.id ?? "") === reelId,
    )
    .map((entity) => ({
      id: entity.id,
      name: entity.name,
      reelId,
      camera_plan: (entity.data.camera_plan as AnimationDirectionView["camera_plan"]) ?? [],
      transition_plan:
        (entity.data.transition_plan as AnimationDirectionView["transition_plan"]) ?? [],
      caption: (entity.data.caption as AnimationDirectionView["caption"]) ?? {},
      music: (entity.data.music as AnimationDirectionView["music"]) ?? {},
      title_cards:
        (entity.data.title_cards as AnimationDirectionView["title_cards"]) ?? {},
      export_defaults:
        (entity.data.export_defaults as AnimationDirectionView["export_defaults"]) ?? {},
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

// --------------------------------------------------------------------
// v1.18.0 -- "Cinematic Animation Studio". A visual overhaul of the
// Studio's read side: a Storyboard (per-frame thumbnails + readiness
// chips) and per-Character Continuity cards (reference vs. candidate
// thumbnails + real drift entries), both derived purely from data
// this Foundation already computes -- `resolveReels()`
// (`StoryReel/storyReelProfile.ts`, itself built on Book Studio's own
// `resolveBooks()`) for the per-page Scene/Artwork/Voice resolution,
// and the real `ReelContinuityReportResponse`
// (`getReelContinuityReport()`) for per-page identity-continuity
// results. No new backend endpoint, no fabricated field -- exactly
// the "read-only browsing is client-side" convention this Studio (and
// every other Studio's own `*Profile.ts`) already follows.

import { resolveReels as resolveStoryReels } from "../StoryReel/storyReelProfile";
import type { ReelBook } from "../StoryReel/storyReelProfile";

import type {
  DriftEntry,
  ScenePageContinuityStatus,
} from "../../api/animationStudio";

export interface StoryboardFrame {
  /** 1-based frame number, matching the exact ordering
   * `numeria_forge.reel.resolve_reel()` (and this Studio's own
   * `previewResult.frames`) assigns -- Book page order, since a
   * Reel's frames are its Book's pages in `page_number` order. */
  frameNumber: number;
  pageId: string;
  sceneId: string | null;
  sceneName: string;
  /** The published Scene Illustration take backing this frame's
   * artwork, when one exists -- `mediaUrl("artwork-take", id)` for a
   * thumbnail. `null` means Book Studio's own `ready` gate would
   * already report this page incomplete. */
  artworkTakeId: string | null;
  artworkReady: boolean;
  /** This scene's narration read-along voice take, when one has been
   * generated and published -- narration voice is optional by design
   * (see `storyReelProfile.ts`'s own docstring), so `voicePresent:
   * false` is never itself a readiness failure, only a fact to show. */
  voicePresent: boolean;
  /** This frame's own worst-status-wins identity-continuity result,
   * from the real `ReelContinuityReportResponse`, when this Reel's
   * continuity report has resolved (matched by `sceneId`, since the
   * continuity report is keyed by page/scene, not frame number). */
  continuityStatus: string | null;
}

/** Every frame of `reelId`'s underlying Book, in exact frame-number
 * order, decorated with the three "is this frame actually ready"
 * signals a producer cares about at a glance -- Artwork, Voice,
 * Continuity. Purely a join of two already-existing client-side
 * resolvers (`resolveStoryReels()` for Book pages, `continuityPages`
 * for identity status); introduces no new resolution logic of its
 * own. Returns an empty array for a Reel whose Book has no composed
 * pages yet, or that resolves to no matching Book at all (e.g. a
 * stale/renamed Book id) -- the caller's own empty state handles both
 * identically ("nothing to storyboard yet"). */
export function resolveReelStoryboard(
  entities: CanonEntity[],
  bookId: string,
  continuityPages: ScenePageContinuityStatus[],
): StoryboardFrame[] {
  const reelBooks: ReelBook[] = resolveStoryReels(entities);
  const reelBook = reelBooks.find((book) => book.id === bookId);
  if (!reelBook) return [];

  const continuityBySceneId = new Map<string, ScenePageContinuityStatus>();
  for (const page of continuityPages) {
    if (page.scene_id) continuityBySceneId.set(page.scene_id, page);
  }

  return reelBook.scenes.map((reelScene, index) => {
    const { page, scene, voiceTake } = reelScene;
    const artworkTake = page.dependencies.artworkTake;
    const continuityPage = scene ? continuityBySceneId.get(scene.id) : undefined;

    return {
      frameNumber: index + 1,
      pageId: page.id,
      sceneId: scene?.id ?? null,
      sceneName: scene?.name ?? page.title,
      artworkTakeId: artworkTake?.id ?? null,
      artworkReady: page.ready,
      voicePresent: voiceTake !== null,
      continuityStatus: continuityPage?.status ?? null,
    };
  });
}

/** Every locked-trait drift a Character's own per-take
 * `CharacterIdentityResult.drift` entries recorded, read straight out
 * of the real `ScenePageContinuityStatus.identity_evaluation` blob
 * (`ContinuityReport.to_dict()`'s own `characters[].drift[]` shape --
 * see `continuity/model.py`'s `DriftEntry.to_dict()`). This function
 * does no evaluation of its own; it only narrows the untyped
 * `Record<string, unknown>` the API client leaves this field as
 * (deliberately -- `identity_evaluation` is read-only display data,
 * never round-tripped) into the shape this Studio actually renders. */
function readCharacterEntries(
  identityEvaluation: Record<string, unknown>,
): Array<{
  character_id: string;
  character_name: string;
  status: string;
  effective_status: string;
  drift: DriftEntry[];
}> {
  const raw = identityEvaluation.characters;
  if (!Array.isArray(raw)) return [];

  return raw
    .filter((entry): entry is Record<string, unknown> => Boolean(entry) && typeof entry === "object")
    .map((entry) => ({
      character_id: String(entry.character_id ?? ""),
      character_name: String(entry.character_name ?? entry.character_id ?? "Unknown Character"),
      status: String(entry.status ?? "skipped"),
      effective_status: String(entry.effective_status ?? entry.status ?? "skipped"),
      drift: Array.isArray(entry.drift)
        ? (entry.drift as DriftEntry[])
        : [],
    }))
    .filter((entry) => entry.character_id);
}

export interface CharacterContinuityCard {
  characterId: string;
  characterName: string;
  /** Worst `effective_status` this Character reached across every
   * page of the Reel it appears in -- same "worst status wins"
   * rollup reasoning `rollup_take_status()` already uses server-side,
   * applied here across pages instead of across Characters. */
  worstStatus: string;
  /** Every drift entry recorded for this Character on any page,
   * de-duplicated by `(trait, message)` so an identical drift
   * repeated across several pages of the same Reel shows once. */
  drift: DriftEntry[];
  /** One representative frame (the first page this Character's
   * result appeared on) -- its own artwork take is the "Scene Frame"
   * thumbnail. `null` when no page in this Reel actually resolved a
   * take for this Character (shouldn't normally happen, since a
   * `CharacterIdentityResult` only exists on a take that was
   * generated, but handled honestly rather than assumed). */
  sampleFrame: StoryboardFrame | null;
}

const STATUS_SEVERITY: Record<string, number> = {
  skipped: 0,
  passed: 1,
  needs_review: 2,
  overridden: 2,
  failed: 3,
  evaluation_error: 4,
};

function worse(a: string, b: string): string {
  return (STATUS_SEVERITY[b] ?? 0) > (STATUS_SEVERITY[a] ?? 0) ? b : a;
}

/** One card per Character that appears anywhere in this Reel's
 * continuity report -- rolled up from the real per-page
 * `identity_evaluation.characters[]` entries `ReelContinuityReportResponse`
 * already carries. Never recomputes a status or a drift value; only
 * groups and de-duplicates what the backend already evaluated. */
export function buildCharacterContinuityCards(
  pages: ScenePageContinuityStatus[],
  storyboard: StoryboardFrame[],
): CharacterContinuityCard[] {
  const framesByPageId = new Map(storyboard.map((frame) => [frame.pageId, frame]));

  const cards = new Map<string, CharacterContinuityCard>();
  const seenDrift = new Map<string, Set<string>>();

  for (const page of pages) {
    const entries = readCharacterEntries(page.identity_evaluation ?? {});
    const frame = framesByPageId.get(page.page_id) ?? null;

    for (const entry of entries) {
      let card = cards.get(entry.character_id);
      if (!card) {
        card = {
          characterId: entry.character_id,
          characterName: entry.character_name,
          worstStatus: "skipped",
          drift: [],
          sampleFrame: frame,
        };
        cards.set(entry.character_id, card);
        seenDrift.set(entry.character_id, new Set());
      }

      card.worstStatus = worse(card.worstStatus, entry.effective_status);
      if (!card.sampleFrame && frame) card.sampleFrame = frame;

      const seen = seenDrift.get(entry.character_id)!;
      for (const driftEntry of entry.drift) {
        const key = `${driftEntry.trait}::${driftEntry.message}`;
        if (seen.has(key)) continue;
        seen.add(key);
        card.drift.push(driftEntry);
      }
    }
  }

  return Array.from(cards.values()).sort((a, b) =>
    a.characterName.localeCompare(b.characterName),
  );
}

/** Tier-3 portrait resolution (`continuity.reference.resolve_identity_reference()`'s
 * own "published character artwork" fallback), reused here purely to
 * find a representative reference *thumbnail* for a Continuity card --
 * never for any actual identity judgment, which stays entirely
 * server-side. Walks `Artwork.character.id` -> published
 * `ArtworkTake.artwork.id`, the exact `HAS_ARTWORK`/`HAS_ARTWORK_TAKE`
 * pointers `artwork.pipeline.generate_take()` already writes. Returns
 * `null` when this Character has no published portrait artwork yet
 * (Character Bootstrap) -- the caller's own empty state, not an
 * error. */
export function resolveCharacterPortraitTakeId(
  entities: CanonEntity[],
  characterId: string,
): string | null {
  function readPointerId(value: unknown): string | null {
    if (value && typeof value === "object") {
      const id = (value as { id?: unknown }).id;
      return typeof id === "string" && id ? id : null;
    }
    return null;
  }

  const artworkIds = entities
    .filter((entity) => entity.type === "Artwork")
    .filter((entity) => readPointerId(entity.data.character) === characterId)
    .map((entity) => entity.id);

  if (artworkIds.length === 0) return null;

  const artworkIdSet = new Set(artworkIds);
  const publishedTake = entities.find(
    (entity) =>
      entity.type === "ArtworkTake" &&
      entity.data.published === true &&
      artworkIdSet.has(readPointerId(entity.data.artwork) ?? ""),
  );

  return publishedTake?.id ?? null;
}
