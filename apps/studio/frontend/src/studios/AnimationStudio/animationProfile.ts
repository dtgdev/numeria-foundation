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
