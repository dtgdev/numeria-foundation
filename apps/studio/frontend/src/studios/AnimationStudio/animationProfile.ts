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
import { NARRATIVE_BEATS } from "../StoryStudio/storyProfile";

import type {
  AnimationPreviewResult,
  DirectionDiagnostic,
  DriftEntry,
  PreviewFrame,
  ReelContinuityReportResponse,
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
  /** This frame's Scene's own authored `narrative_beat` (one of the 8
   * Pixar-style beats `StoryStudio/storyProfile.ts`'s `NARRATIVE_BEATS`
   * already governs) -- `""` when the Scene has none authored yet.
   * v1.23.0 ("Story-Aware Director's Assistant"): the same real field
   * Story Studio's own Timeline already reads, reused here rather than
   * re-derived, so Animation Studio can never disagree with Story
   * Studio about which beat a Scene occupies. */
  narrativeBeat: string;
  /** This frame's Scene's own authored `participants:` list (real
   * Character ids, the same field `KnowledgeQuery.scenes_for_character()`
   * reads server-side) -- `[]` when the Scene has none authored. */
  participantIds: string[];
  /** This frame's Scene's own authored `concepts:` list (real Concept
   * ids) -- `[]` when the Scene has none authored. */
  conceptIds: string[];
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
/** Defensively reads a Scene's `participants:`/`concepts:` list as
 * plain Canon ids -- real content authors these as a flat list of id
 * strings (see any real Scene's knowledge/scenes/<slug>/entity.yaml), but this also
 * tolerates the `- id: X` pointer-object shape other Canon fields use
 * elsewhere, so a differently-authored Scene never silently drops its
 * story-aware signal instead of erroring loudly some other way. */
function readIdList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];

  return value
    .map((entry) => {
      if (typeof entry === "string") return entry;
      if (entry && typeof entry === "object") {
        const id = (entry as { id?: unknown }).id;
        return typeof id === "string" ? id : null;
      }
      return null;
    })
    .filter((id): id is string => Boolean(id));
}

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
    const { page, scene, voiceTake, narrativeBeat } = reelScene;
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
      narrativeBeat,
      participantIds: readIdList(scene?.data.participants),
      conceptIds: readIdList(scene?.data.concepts),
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

// --------------------------------------------------------------------
// v1.19.0 -- "Timeline-Centric Redesign". A second creative-director
// pass (score 8.8/10 -> target 9.7+) asked for a visual, timeline-
// first interface instead of a form-heavy one: an Animatic Player
// (real per-frame images sequenced by each frame's own real
// `duration_ms` -- never a decoded video, this Foundation still adds
// no video-decode capability), icon camera controls, a visual
// transition chain, richer Storyboard status chips, one-click style/
// platform presets, and a readiness dashboard. Every helper below
// only reshapes or bulk-writes fields this Foundation already
// resolves or already persists on `AnimationDirection` -- no new
// backend capability, no fabricated per-trait score (that remains
// declined -- see `buildCharacterContinuityCards()`'s own docstring
// above for why).

/** `"1:23"` from a millisecond count -- for the Animatic Player's
 * elapsed/total timecode. Real input only (summed real per-frame
 * `duration_ms`, or a running playback clock), never a guess. */
export function formatTimecode(ms: number): string {
  const totalSeconds = Math.max(0, Math.round(ms / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

/** One entry per `CAMERA_MODES` vocabulary value (`api/animationStudio
 * .ts`'s own governed list) -- a short glyph + human label for icon-
 * based camera controls, replacing the old radio-button list. Purely
 * a display mapping over a fixed, already-governed vocabulary; adds
 * no new camera behavior. */
export const CAMERA_MODE_META: Record<string, { icon: string; label: string }> = {
  static: { icon: "▭", label: "Static" },
  zoom_in: { icon: "\u{1F50D}+", label: "Zoom In" },
  zoom_out: { icon: "\u{1F50D}−", label: "Zoom Out" },
  pan_left: { icon: "←", label: "Pan Left" },
  pan_right: { icon: "→", label: "Pan Right" },
  pan_up: { icon: "↑", label: "Pan Up" },
  pan_down: { icon: "↓", label: "Pan Down" },
};

/** One entry per `TRANSITION_TYPES` vocabulary value -- a mnemonic
 * glyph + human label for the visual transition chain, replacing the
 * old plain `<select>`-only table. */
export const TRANSITION_TYPE_META: Record<string, { icon: string; label: string }> = {
  fade: { icon: "◐", label: "Fade" },
  dissolve: { icon: "⚙", label: "Dissolve" },
  wipeleft: { icon: "◁", label: "Wipe Left" },
  wiperight: { icon: "▷", label: "Wipe Right" },
  slideleft: { icon: "⇤", label: "Slide Left" },
  slideright: { icon: "⇥", label: "Slide Right" },
  circleopen: { icon: "◯", label: "Circle Open" },
  circleclose: { icon: "◉", label: "Circle Close" },
};

/** One direction-style preset -- a one-click bulk-write over fields
 * `AnimationDirection` already persists (`camera_plan`, global
 * `export_defaults.transition_type`/`transition_s`, `caption.position`/
 * `fade_s`). Deliberately generic style *descriptions* (Cinematic,
 * Documentary, ...) rather than named-studio styles (Disney/Pixar/
 * Marvel/Ghibli, as the critique suggested) -- this Foundation has no
 * license or affiliation to reference a specific studio's house style
 * by name. `cameraMode`/`zoom` are applied uniformly to every current
 * Storyboard frame; a producer can still hand-tune any individual
 * frame afterward exactly as before. */
export interface DirectionPreset {
  id: string;
  name: string;
  description: string;
  cameraMode: string;
  zoom?: number;
  transitionType: string;
  transitionS: number;
  captionPosition: string;
  captionFadeS: number;
}

export const DIRECTION_PRESETS: DirectionPreset[] = [
  {
    id: "cinematic",
    name: "Cinematic",
    description: "Slow zoom-in on every frame, gentle fades between scenes.",
    cameraMode: "zoom_in",
    zoom: 1.15,
    transitionType: "fade",
    transitionS: 0.6,
    captionPosition: "bottom",
    captionFadeS: 0.4,
  },
  {
    id: "documentary",
    name: "Documentary",
    description: "Static frames, quick dissolves -- lets the artwork speak for itself.",
    cameraMode: "static",
    transitionType: "dissolve",
    transitionS: 0.3,
    captionPosition: "bottom",
    captionFadeS: 0.2,
  },
  {
    id: "educational",
    name: "Educational",
    description: "Static frames, clean wipes -- easy to follow, nothing distracting.",
    cameraMode: "static",
    transitionType: "wipeleft",
    transitionS: 0.5,
    captionPosition: "bottom",
    captionFadeS: 0.3,
  },
  {
    id: "dynamic",
    name: "Dynamic",
    description: "Zoom-in on every frame, snappy slides between scenes.",
    cameraMode: "zoom_in",
    zoom: 1.25,
    transitionType: "slideleft",
    transitionS: 0.4,
    captionPosition: "bottom",
    captionFadeS: 0.2,
  },
  {
    id: "gentle-pan",
    name: "Gentle Pan",
    description: "Slow pan-right across every frame, soft circle transitions.",
    cameraMode: "pan_right",
    transitionType: "circleopen",
    transitionS: 0.6,
    captionPosition: "bottom",
    captionFadeS: 0.4,
  },
];

/** One export-platform preset -- a one-click bulk-write over
 * `export_defaults.width`/`height`/`fps`, the exact fields v0.76.0's
 * pipeline has honored since day one (this release doesn't add any
 * new export target -- MP4 remains the only rendered format; a
 * "TikTok" preset here means "an MP4 sized for TikTok," not a TikTok
 * upload integration this Foundation doesn't have). */
export interface ExportPlatformPreset {
  id: string;
  name: string;
  description: string;
  width: number;
  height: number;
  fps: number;
}

export const EXPORT_PLATFORM_PRESETS: ExportPlatformPreset[] = [
  { id: "youtube", name: "YouTube", description: "1920×1080, landscape", width: 1920, height: 1080, fps: 30 },
  { id: "landscape-720", name: "720p", description: "1280×720, landscape", width: 1280, height: 720, fps: 30 },
  { id: "4k", name: "4K", description: "3840×2160, landscape", width: 3840, height: 2160, fps: 30 },
  { id: "portrait", name: "TikTok / Reels / Shorts", description: "1080×1920, portrait", width: 1080, height: 1920, fps: 30 },
  { id: "square", name: "Instagram Feed", description: "1080×1080, square", width: 1080, height: 1080, fps: 30 },
];

export type ReadinessCategoryStatus = "pass" | "warn" | "fail" | "pending";

export interface ReadinessCategory {
  label: string;
  status: ReadinessCategoryStatus;
  detail: string;
}

/** Buckets `AnimationPreviewResult.readiness` (real `Diagnostic`s the
 * resolver already emits -- one per `animation.<category>-ready` /
 * `animation.missing-<category>` code) into the categories those
 * codes actually name (Story/Artwork/Voice/Music/Credits), plus a
 * Continuity row from the separately-fetched, also-real
 * `ReelContinuityReportResponse.status`. Never invents a category
 * this resolver doesn't itself report on (no "Camera"/"Transitions"
 * pass/fail row -- both always resolve to a default, so there is no
 * real fail state for either to honestly report). `"pending"` means
 * this category hasn't been evaluated yet (e.g. resolution stopped
 * early on a hard error) -- excluded from the percent calculation
 * below, never silently counted as a pass. */
export function readinessCategories(
  readiness: DirectionDiagnostic[] | undefined,
  continuityStatus: string | undefined,
): ReadinessCategory[] {
  const SEVERITY_RANK: Record<string, number> = { INFO: 0, WARNING: 1, ERROR: 2 };
  const CATEGORY_CODES: Array<{ label: string; match: (code: string) => boolean }> = [
    { label: "Story", match: (c) => c.includes("story") || c.includes("no-frames") || c.includes("mismatch") },
    { label: "Artwork", match: (c) => c.includes("artwork") },
    { label: "Voice", match: (c) => c.includes("voice") },
    { label: "Music", match: (c) => c.includes("music") },
    { label: "Credits", match: (c) => c.includes("credits") },
  ];

  const categories: ReadinessCategory[] = CATEGORY_CODES.map(({ label, match }) => {
    const matches = (readiness ?? []).filter((d) => match(d.code));
    if (matches.length === 0) return { label, status: "pending", detail: "Not yet evaluated." };
    const worst = matches.reduce((a, b) =>
      (SEVERITY_RANK[b.severity] ?? 0) > (SEVERITY_RANK[a.severity] ?? 0) ? b : a,
    );
    const status: ReadinessCategoryStatus =
      worst.severity === "ERROR" ? "fail" : worst.severity === "WARNING" ? "warn" : "pass";
    return { label, status, detail: worst.message };
  });

  if (continuityStatus && continuityStatus !== "skipped") {
    const status: ReadinessCategoryStatus =
      continuityStatus === "passed"
        ? "pass"
        : continuityStatus === "needs_review" || continuityStatus === "overridden"
          ? "warn"
          : "fail";
    categories.push({ label: "Continuity", status, detail: `Reel-wide status: ${continuityStatus}` });
  }

  return categories;
}

/** `(percent ready, passing count, determinate count)` -- only
 * categories with a real determinate status count toward the
 * denominator (a `"pending"` category is excluded rather than
 * assumed passing or failing). Returns `null` when nothing is
 * determinate yet (nothing to show a percentage for honestly). */
export function readinessSummary(
  categories: ReadinessCategory[],
): { percent: number; passing: number; total: number } | null {
  const determinate = categories.filter((c) => c.status !== "pending");
  if (determinate.length === 0) return null;
  const passing = determinate.filter((c) => c.status === "pass").length;
  return { percent: Math.round((passing / determinate.length) * 100), passing, total: determinate.length };
}

export type { AnimationPreviewResult, DirectionDiagnostic, PreviewFrame, ReelContinuityReportResponse };

// --------------------------------------------------------------------
// v1.20.0 -- "Director Timeline + Director's Notes". The critique's
// remaining big ask was a horizontal, duration-proportional timeline
// (shipped in AnimationStudio.tsx directly, using real per-frame
// `duration_ms` for segment widths) and an "AI Director" suggestions
// panel. The suggestions here are deliberately rule-based over real,
// already-resolved data -- never a fabricated confidence score or an
// LLM call this Foundation doesn't have wired up for this purpose.
// Each suggestion traces to one concrete, inspectable condition; only
// the one condition with a safe, unambiguous mechanical fix
// (a long static hold) gets a real one-click Apply.

export interface DirectorNote {
  id: string;
  message: string;
  /** Only set when there's a safe, unambiguous, mechanical fix this
   * Studio can make on the producer's behalf (currently: adding a
   * gentle zoom to a long static hold). Every other note is
   * informational -- pointing at something a human should look at,
   * never auto-applied, since there's no honest way to fabricate a
   * music path, a title string, or a continuity fix. */
  applyFrame?: number;
  applyMode?: string;
  applyZoom?: number;
  /** v1.23.0 ("Story-Aware Director's Assistant") -- the one concrete,
   * inspectable fact this note traces to (e.g. "Character
   * introduction", "Critical narrative beat", "Educational moment").
   * Every note built by `buildDirectorNotes()` sets this now; kept
   * optional on the type rather than widening every existing note
   * literal, since a reason string is documentation for the producer,
   * not a value anything branches on. */
  reason?: string;
}

/** Every note traces to one real, already-resolved fact:
 * `PreviewFrame.duration_ms`/`camera_mode`/`duration_source` (the
 * compiled manifest's own values), `draft.music`/`title_cards` (the
 * Direction's own authored fields), or
 * `ScenePageContinuityStatus.status` (the real per-page identity
 * evaluation). No trait is invented, no percentage is attached. */
export function buildDirectorNotes(params: {
  storyboard: StoryboardFrame[];
  previewFrames: PreviewFrame[];
  draft: AnimationDirectionView;
  continuityPages: ScenePageContinuityStatus[];
  /** v1.23.0 -- real per-frame story signals (`buildStoryBeatContexts()`
   * below), keyed by `frameNumber`. Optional so every existing caller
   * keeps compiling; omitting it just means the three new story-aware
   * note types below never fire (an honest "nothing to say" rather
   * than a crash). */
  storyBeatContexts?: Map<number, StoryBeatContext>;
}): DirectorNote[] {
  const { storyboard, previewFrames, draft, continuityPages, storyBeatContexts } = params;
  const notes: DirectorNote[] = [];
  const LONG_HOLD_MS = 10000;

  for (const frame of storyboard) {
    const previewFrame = previewFrames.find((f) => f.frame_number === frame.frameNumber);
    const cameraEntry = draft.camera_plan.find((e) => e.frame === frame.frameNumber);
    const effectiveMode = cameraEntry?.mode ?? previewFrame?.camera_mode ?? "static";
    const context = storyBeatContexts?.get(frame.frameNumber);

    if (effectiveMode === "static" && previewFrame && previewFrame.duration_ms >= LONG_HOLD_MS) {
      notes.push({
        id: `long-hold-${frame.frameNumber}`,
        message: `Frame ${frame.frameNumber} (${frame.sceneName}) holds for ${Math.round(previewFrame.duration_ms / 1000)}s with no camera movement -- a slow zoom could add motion.`,
        applyFrame: frame.frameNumber,
        applyMode: "zoom_in",
        applyZoom: 1.15,
        reason: "Long static hold",
      });
    }

    if (previewFrame && previewFrame.duration_source === "fallback") {
      notes.push({
        id: `fallback-timing-${frame.frameNumber}`,
        message: `Frame ${frame.frameNumber} (${frame.sceneName}) uses a default length -- no narration take to time it against. Worth a manual check.`,
        reason: "No narration to time against",
      });
    }

    // v1.23.0 -- "Story-Aware Direction". Every condition below traces
    // to a real, already-authored Scene field (`narrative_beat`,
    // `participants`, `concepts`) -- never a fabricated importance
    // score or an inferred emotional read. See `buildStoryBeatContexts()`
    // for how each signal is derived.
    if (context && context.firstAppearanceNames.length > 0) {
      const names = context.firstAppearanceNames.join(" and ");
      notes.push({
        id: `first-appearance-${frame.frameNumber}`,
        message: `Frame ${frame.frameNumber} (${frame.sceneName}) is ${names}'s first appearance in this Reel -- holding a beat longer here lets the introduction land.`,
        reason: "Character introduction",
      });
    }

    if (context && context.importance === "critical" && effectiveMode === "static") {
      notes.push({
        id: `critical-beat-${frame.frameNumber}`,
        message: `Frame ${frame.frameNumber} (${frame.sceneName}) is the story's "${context.narrativeBeatLabel}" beat -- a pivotal turning point with no camera movement yet. A slow push-in could give it more weight.`,
        applyFrame: frame.frameNumber,
        applyMode: "zoom_in",
        applyZoom: 1.15,
        reason: "Critical narrative beat",
      });
    }

    if (context && context.introducedConceptNames.length > 0) {
      const names = context.introducedConceptNames.join(", ");
      notes.push({
        id: `concept-introduced-${frame.frameNumber}`,
        message: `Frame ${frame.frameNumber} (${frame.sceneName}) introduces ${names} -- worth keeping the caption visible a little longer here.`,
        reason: "Educational moment",
      });
    }
  }

  for (const page of continuityPages) {
    if (page.status === "needs_review" || page.status === "failed" || page.status === "evaluation_error") {
      const frame = storyboard.find((f) => f.pageId === page.page_id);
      notes.push({
        id: `continuity-${page.page_id}`,
        message: `Character identity ${page.status.replace(/_/g, " ")} on ${frame ? `Frame ${frame.frameNumber}` : page.scene_name ?? "a page"} -- check Character Identity Continuity above before exporting.`,
        reason: "Identity continuity issue",
      });
    }
  }

  if (!draft.music.path) {
    notes.push({
      id: "no-music",
      message: "No music track configured -- consider adding one for a fuller cinematic feel.",
      reason: "Missing music track",
    });
  }

  if (!draft.title_cards.intro_title) {
    notes.push({ id: "no-intro", message: "No intro title set.", reason: "Missing title card" });
  }
  if (!draft.title_cards.outro_title) {
    notes.push({ id: "no-outro", message: "No outro title set.", reason: "Missing title card" });
  }

  return notes;
}

// --------------------------------------------------------------------
// v1.23.0 -- "Story-Aware Director's Assistant". The creative-director
// vision doc's Pillar 3 ("Story-Aware Direction") and Pillar 4
// ("Director's Assistant") asked for recommendations no traditional
// video editor could make -- because they require knowing the Book,
// Characters, and Story, not just the pixels. This Foundation already
// has that data, real and already-governed: a Scene's own authored
// `narrative_beat` (the same 8-beat vocabulary Story Studio's Timeline
// renders, v0.63.0), `participants` (Character ids, the same field
// `KnowledgeQuery.scenes_for_character()` reads server-side, v1.7.0),
// and `concepts` (Concept ids). Nothing here is computer-vision or an
// LLM call -- every signal below is a real fact already sitting on the
// Scene entity, read once and reused, the same discipline
// `buildCharacterContinuityCards()` and `buildDirectorNotes()` above
// already hold to.

/** Which of the 8 Pixar-style beats (`StoryStudio/storyProfile.ts`'s
 * own governed `NARRATIVE_BEATS` list) mark a real dramatic turning
 * point versus a connective beat. `first_failure`/`discovery`/
 * `victory` are where a story's stakes visibly change -- the beats a
 * human director would naturally slow down for; `origin`/`call`/
 * `mentor`/`lesson`/`next_adventure` carry the story forward without
 * that same reversal. A real, documented editorial judgment call
 * (not a fabricated per-scene score) applied uniformly over an
 * already-governed vocabulary -- the same kind of call
 * `DIRECTION_PRESETS`' style choices above already make in the open. */
export const NARRATIVE_BEAT_IMPORTANCE: Record<string, "critical" | "standard"> = {
  origin: "standard",
  call: "standard",
  first_failure: "critical",
  mentor: "standard",
  discovery: "critical",
  victory: "critical",
  lesson: "standard",
  next_adventure: "standard",
};

const NARRATIVE_BEAT_LABELS: Record<string, string> = Object.fromEntries(
  NARRATIVE_BEATS.map((beat) => [beat.key, beat.label]),
);

export interface StoryBeatContext {
  frameNumber: number;
  narrativeBeat: string;
  narrativeBeatLabel: string;
  importance: "critical" | "standard" | "unset";
  /** Characters whose earliest appearance anywhere in this Reel's
   * frame order is this frame -- computed purely from each frame's
   * own real `participantIds`, never a second, competing definition
   * of "first appearance" from `KnowledgeQuery.scenes_for_character()`
   * (which answers a different question: every Scene in the whole
   * Book, not just this Reel's frames). */
  firstAppearanceNames: string[];
  /** Concepts whose earliest appearance anywhere in this Reel's frame
   * order is this frame, by the same first-occurrence rule. */
  introducedConceptNames: string[];
}

/** One `StoryBeatContext` per Storyboard frame, keyed by `frameNumber`
 * -- the single place Pillar 3's "Story Beat / Recommendation /
 * Reason" signals are derived, so both the Director's Assistant notes
 * (`buildDirectorNotes()` above) and the Frame Inspector's Story
 * Context strip (`AnimationStudio.tsx`) read the identical computed
 * result instead of two independently-drifting implementations. */
export function buildStoryBeatContexts(
  storyboard: StoryboardFrame[],
  entities: CanonEntity[],
): Map<number, StoryBeatContext> {
  const nameById = new Map(entities.map((entity) => [entity.id, entity.name]));

  const firstFrameForCharacter = new Map<string, number>();
  const firstFrameForConcept = new Map<string, number>();

  for (const frame of storyboard) {
    for (const characterId of frame.participantIds) {
      if (!firstFrameForCharacter.has(characterId)) {
        firstFrameForCharacter.set(characterId, frame.frameNumber);
      }
    }
    for (const conceptId of frame.conceptIds) {
      if (!firstFrameForConcept.has(conceptId)) {
        firstFrameForConcept.set(conceptId, frame.frameNumber);
      }
    }
  }

  const contexts = new Map<number, StoryBeatContext>();

  for (const frame of storyboard) {
    const firstAppearanceNames = frame.participantIds
      .filter((id) => firstFrameForCharacter.get(id) === frame.frameNumber)
      .map((id) => nameById.get(id) ?? id);

    const introducedConceptNames = frame.conceptIds
      .filter((id) => firstFrameForConcept.get(id) === frame.frameNumber)
      .map((id) => nameById.get(id) ?? id);

    const beat = frame.narrativeBeat;
    contexts.set(frame.frameNumber, {
      frameNumber: frame.frameNumber,
      narrativeBeat: beat,
      narrativeBeatLabel: beat ? (NARRATIVE_BEAT_LABELS[beat] ?? beat) : "",
      importance: beat ? (NARRATIVE_BEAT_IMPORTANCE[beat] ?? "standard") : "unset",
      firstAppearanceNames,
      introducedConceptNames,
    });
  }

  return contexts;
}
