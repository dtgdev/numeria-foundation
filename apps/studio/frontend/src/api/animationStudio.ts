/** Client for `/api/animation-studio` (v0.84.0 -- "Animation Studio
 * Foundation"). Mirrors `api/bookStudio.ts`'s fetch-wrapper convention.
 *
 * Deliberately no GET for a direction's own authored fields --
 * everything about an `AnimationDirection` (camera_plan, transition_plan,
 * caption, music, title_cards, export_defaults) is already visible
 * client-side through `entities`, the full Canon graph `useStudio()`
 * loads once for the whole app (the same "no new endpoint needed, the
 * graph already has it" shape `BookStudio`/`ArtworkStudio` established).
 * This client covers only what the server genuinely needs to do:
 * author/patch a direction, compile a Reel, resolve a preview, and
 * render an MP4. */

const API_BASE_URL = "http://127.0.0.1:8001";

async function request<TResponse>(
  path: string,
  init?: RequestInit,
): Promise<TResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  const payload = (await response.json()) as
    | TResponse
    | { detail?: string | { message?: string } };

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? payload.detail
        : undefined;
    const message =
      detail && typeof detail === "object" ? detail.message : detail;
    throw new Error(
      typeof message === "string"
        ? message
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as TResponse;
}

export interface AnimationDirectionSummary {
  id: string;
  name: string;
  reel_id: string;
}

export interface CameraPlanEntry {
  frame: number;
  mode: string;
  zoom?: number | null;
}

export interface TransitionPlanEntry {
  after_frame: number;
  type: string;
  duration_s?: number | null;
}

export interface CaptionSettings {
  position?: string | null;
  fontsize?: number | null;
  fade_s?: number | null;
  safe_margin?: number | null;
}

export interface MusicSettings {
  path?: string | null;
  volume?: number | null;
  fade_in_s?: number | null;
  fade_out_s?: number | null;
}

export interface TitleCardSettings {
  intro_title?: string | null;
  intro_duration_s?: number | null;
  outro_title?: string | null;
  outro_duration_s?: number | null;
  credits_lines?: string[] | null;
  credits_duration_s?: number | null;
}

export interface ExportDefaults {
  width?: number | null;
  height?: number | null;
  fps?: number | null;
  crf?: number | null;
  preset?: string | null;
  transition_type?: string | null;
  transition_s?: number | null;
}

export interface AnimationDirectionUpdateRequest {
  name?: string | null;
  camera_plan?: CameraPlanEntry[] | null;
  transition_plan?: TransitionPlanEntry[] | null;
  caption?: CaptionSettings | null;
  music?: MusicSettings | null;
  title_cards?: TitleCardSettings | null;
  export_defaults?: ExportDefaults | null;
}

export interface DirectionDiagnostic {
  severity: string;
  code: string;
  message: string;
}

export interface AnimationCompileResult {
  reel_id: string;
  success: boolean;
  frame_count: number;
  diagnostics: DirectionDiagnostic[];
  artifact_paths: string[];
}

export interface PreviewFrame {
  frame_number: number;
  title: string;
  camera_mode: string;
  /** v1.19.0 -- real per-frame timing off the compiled Reel's own
   * manifest.json (`duration_ms`/`duration_source`), not fabricated
   * client-side -- powers the Animatic Player's Play/Pause and
   * elapsed/total timecode. `duration_source` is `"voice"` when a
   * frame's length comes from its own narration take's real runtime,
   * `"fallback"` otherwise (a fixed default length). */
  duration_ms: number;
  duration_source: string;
  caption_text: string;
  /** v1.21.0 -- real voice-take id off the same compiled manifest
   * frame dict, `null` when this frame has no voice take. Powers the
   * Animatic Player's narration audio (`mediaUrl("voice-take", id)`)
   * -- never a guessed/derived id. */
  voice_take_id: string | null;
  /** v1.22.0 -- "Caption Safe Zone". The *effective*, already-resolved
   * caption position for this exact frame -- straight off the backend's
   * `_resolve_caption_position()`, the identical helper a real MP4
   * export itself calls per frame. Never the raw authored
   * `caption.position` (which can be the placeholder `"auto"`) and
   * never recomputed client-side, so the Animatic Player can never
   * show a caption position a real export wouldn't produce. */
  caption_position: string;
}

export interface AnimationPreviewResult {
  reel_id: string;
  animation_direction_id: string;
  ready: boolean;
  readiness: DirectionDiagnostic[];
  frames: PreviewFrame[];
  intro_title: string | null;
  outro_title: string | null;
  credits_lines: string[];
  music_path: string | null;
  transition_type: string;
  transition_s: number;
}

export interface AnimationExportResult {
  reel_id: string;
  animation_direction_id: string;
  output_path: string;
  frame_count: number;
  duration_seconds: number;
  file_size_bytes: number;
  diagnostics: DirectionDiagnostic[];
}

export function createAnimationDirection(
  reelId: string,
  name?: string,
): Promise<AnimationDirectionSummary> {
  return request<AnimationDirectionSummary>(
    `/api/animation-studio/reels/${reelId}/directions`,
    { method: "POST", body: JSON.stringify({ name: name ?? null }) },
  );
}

export function updateAnimationDirection(
  directionId: string,
  body: AnimationDirectionUpdateRequest,
): Promise<AnimationDirectionSummary> {
  return request<AnimationDirectionSummary>(
    `/api/animation-studio/directions/${directionId}`,
    { method: "PATCH", body: JSON.stringify(body) },
  );
}

export function compileReelForAnimation(reelId: string): Promise<AnimationCompileResult> {
  return request<AnimationCompileResult>(
    `/api/animation-studio/reels/${reelId}/compile`,
    { method: "POST" },
  );
}

export function previewAnimationDirection(directionId: string): Promise<AnimationPreviewResult> {
  return request<AnimationPreviewResult>(
    `/api/animation-studio/directions/${directionId}/preview`,
  );
}

export function exportAnimationDirection(directionId: string): Promise<AnimationExportResult> {
  return request<AnimationExportResult>(
    `/api/animation-studio/directions/${directionId}/export`,
    { method: "POST" },
  );
}

/** URL for one rendered artifact under this reel's own build
 * directory -- most often `"animations/{directionId}.mp4"` -- handed
 * straight to a `<video>` element. 404s until `exportAnimationDirection`
 * has actually written that file at least once. */
export function animationArtifactUrl(reelId: string, artifactPath: string): string {
  return `${API_BASE_URL}/api/animation-studio/reels/${reelId}/artifacts/${artifactPath}`;
}

// --------------------------------------------------------------------
// v1.16.0 -- "Character Identity Consistency for Production". A Reel-
// wide rollup of the per-page Character Identity Continuity results
// this Reel's own published takes carry -- read-only, computed fresh
// from Canon on every request (no separate persisted report).

export interface DriftEntry {
  trait: string;
  severity: string;
  message: string;
  reference_value?: string;
  candidate_value?: string;
}

export interface ScenePageContinuityStatus {
  page_id: string;
  scene_id: string | null;
  scene_name: string | null;
  take_id: string | null;
  status:
    | "passed"
    | "needs_review"
    | "failed"
    | "evaluation_error"
    | "skipped"
    | "overridden"
    | string;
  identity_evaluation: Record<string, unknown>;
}

export interface ReelContinuityReportResponse {
  reel_id: string;
  status:
    | "passed"
    | "needs_review"
    | "failed"
    | "evaluation_error"
    | "skipped"
    | "overridden"
    | string;
  pages: ScenePageContinuityStatus[];
}

export function getReelContinuityReport(reelId: string): Promise<ReelContinuityReportResponse> {
  return request<ReelContinuityReportResponse>(
    `/api/animation-studio/reels/${reelId}/continuity`,
  );
}

export const CAMERA_MODES = [
  "static",
  "zoom_in",
  "zoom_out",
  "pan_left",
  "pan_right",
  "pan_up",
  "pan_down",
] as const;

export const TRANSITION_TYPES = [
  "fade",
  "dissolve",
  "wipeleft",
  "wiperight",
  "slideleft",
  "slideright",
  "circleopen",
  "circleclose",
] as const;

// v1.22.0 -- "Caption Safe Zone" added "bottom-safe" (the new code-
// level default when a Direction omits `caption.position` entirely --
// see `animation.resolver`) and "auto" (per-frame, resolved from real
// CompositionBible `text_safe_area` data -- see CAPTION_POSITION_LABELS
// below). "bottom"/"top"/"middle"/"hidden" are untouched, byte-identical
// legacy values.
export const CAPTION_POSITIONS = [
  "bottom-safe",
  "auto",
  "top",
  "bottom",
  "middle",
  "hidden",
] as const;

/** Human-readable labels for `CAPTION_POSITIONS` -- the raw values
 * stay the real Canon/`ExportConfig` strings (`bottom-safe`, not
 * `bottomSafe` or similar), this is presentation-only. */
export const CAPTION_POSITION_LABELS: Record<(typeof CAPTION_POSITIONS)[number], string> = {
  "bottom-safe": "Bottom (safe zone)",
  auto: "Auto (composition-driven)",
  top: "Top",
  bottom: "Bottom (legacy, no safe zone)",
  middle: "Middle",
  hidden: "Hidden",
};
