import type { CompilerCanonEntity, DependencyGraphEdge } from "./compiler";

export interface GeneratedAsset {
  name: string;
  path: string;
  content: string | null;
}

export interface BuildSceneSummary {
  id: string;
  name: string;
  summary: string | null;
  readme: GeneratedAsset | null;
}

export interface BuildEntityRef {
  id: string;
  name: string;
  type: string;
}

export interface BuildSceneCardSummary {
  id: string;
  name: string;
  book: BuildEntityRef | null;
}

export interface BuildSceneCardDetail extends BuildSceneCardSummary {
  characters_present: BuildEntityRef[];
  concepts_taught: BuildEntityRef[];
  setting: BuildEntityRef | null;
  lesson: BuildEntityRef | null;

  emotional_beat: string | null;
  dialogue_objective: string | null;
  visual_action: string | null;
  animation_cues: string[];
  misconception_addressed: string | null;
  transition_to_lesson: string | null;
  video_adaptation: string | null;

  missing_fields: string[];

  readme: GeneratedAsset | null;
  scene_production_card: GeneratedAsset | null;
}

export interface BuildBookSummary {
  id: string;
  title: string;
  series: string | null;
  summary: string | null;
  scene_count: number;
}

export interface BuildBookDetail extends BuildBookSummary {
  readme: GeneratedAsset | null;
  scenes: BuildSceneSummary[];
}

export interface BuildShotSummary {
  id: string;
  name: string;
  shot_number: number | null;
  camera_framing: string | null;
  duration_seconds: number | null;
  transition: string | null;
  focus_character: BuildEntityRef | null;
  has_dialogue: boolean;
}

export interface BuildShotDetail extends BuildShotSummary {
  scene: BuildEntityRef | null;
  sequence: BuildEntityRef | null;
  motion: string | null;
  dialogue_reference: string | null;
  assets_used: BuildEntityRef[];
  readme: GeneratedAsset | null;
  production_element: GeneratedAsset | null;
}

export interface BuildPageSummary {
  id: string;
  name: string;
  page_number: number | null;
  layout: string | null;
  panel_count: number | null;
}

export interface BuildPageDetail extends BuildPageSummary {
  scene: BuildEntityRef | null;
  illustration_prompt: string | null;
  reading_flow: string | null;
  page_turn: string | null;
  readme: GeneratedAsset | null;
  production_element: GeneratedAsset | null;
}

export interface BuildSequenceSummary {
  id: string;
  name: string;
  pacing: string | null;
  transitions: string | null;
  emotional_arc: string | null;
}

export interface BuildProductionSceneSummary {
  id: string;
  name: string;
  book: BuildEntityRef | null;
  category: string | null;
  shot_count: number;
  page_count: number;
  has_sequence: boolean;
  asset_count: number;
}

export interface BuildProductionSceneDetail
  extends BuildProductionSceneSummary {
  sequence: BuildSequenceSummary | null;
  shots: BuildShotSummary[];
  pages: BuildPageSummary[];
}

export interface BuildAssetSummary {
  id: string;
  name: string;
  asset_type: string | null;
  reusable: boolean;
  used_by_count: number;
}

export interface BuildAssetDetail extends BuildAssetSummary {
  description: string | null;
  sound_cue: string | null;
  used_by: BuildEntityRef[];
  readme: GeneratedAsset | null;
  production_element: GeneratedAsset | null;
}

export interface BuildLessonSummary {
  id: string;
  name: string;
  grade_band: string | null;
  concept_id: string | null;
}

export interface BuildLessonDetail extends BuildLessonSummary {
  lesson: GeneratedAsset | null;
  teacher_guide: GeneratedAsset | null;
  metadata: GeneratedAsset | null;
  worksheet: GeneratedAsset | null;
  practice_questions: GeneratedAsset | null;
  challenge_problems: GeneratedAsset | null;
  discussion_prompts: GeneratedAsset | null;
}

export interface BuildHistoryEntry {
  id: string;
  compiled_at: string;
  success: boolean;
  incremental: boolean;
  stages_executed: number;
  duration_seconds: number | null;
  error_count: number;
  warning_count: number;
  entity_counts: Record<string, number>;
  relationship_count: number;
  affected_entity_count: number | null;
  git_commit: string | null;
}

export interface BuildHistoryDelta {
  field: string;
  before: unknown;
  after: unknown;
}

export interface BuildHistoryComparison {
  before: BuildHistoryEntry;
  after: BuildHistoryEntry;
  deltas: BuildHistoryDelta[];
}

export interface FullGraphResponse {
  nodes: CompilerCanonEntity[];
  edges: DependencyGraphEdge[];
}

export interface CanonRevision {
  commit: string;
  short_commit: string;
  author: string;
  date: string;
  message: string;
}

export interface CanonDiffFileChange {
  status: string;
  path: string;
  diff: string;
}

export interface CanonDiffResponse {
  from_ref: string;
  to_ref: string;
  files: CanonDiffFileChange[];
}

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://127.0.0.1:8001";

async function getJson<T>(
  path: string,
  params?: Record<string, string | number>,
): Promise<T> {
  const query = params
    ? "?" +
      new URLSearchParams(
        Object.fromEntries(
          Object.entries(params).map(([key, value]) => [
            key,
            String(value),
          ]),
        ),
      ).toString()
    : "";

  const response = await fetch(`${API_BASE_URL}${path}${query}`);

  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;

    throw new Error(
      payload?.detail ??
        `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return response.json() as Promise<T>;
}

export function listBooks(): Promise<BuildBookSummary[]> {
  return getJson<BuildBookSummary[]>("/api/build/books");
}

export function getBook(bookId: string): Promise<BuildBookDetail> {
  return getJson<BuildBookDetail>(
    `/api/build/books/${encodeURIComponent(bookId)}`,
  );
}

export function listScenes(): Promise<BuildSceneCardSummary[]> {
  return getJson<BuildSceneCardSummary[]>("/api/build/scenes");
}

export function getScene(sceneId: string): Promise<BuildSceneCardDetail> {
  return getJson<BuildSceneCardDetail>(
    `/api/build/scenes/${encodeURIComponent(sceneId)}`,
  );
}

export function listProductionScenes(): Promise<
  BuildProductionSceneSummary[]
> {
  return getJson<BuildProductionSceneSummary[]>("/api/build/production/scenes");
}

export function getProductionScene(
  sceneId: string,
): Promise<BuildProductionSceneDetail> {
  return getJson<BuildProductionSceneDetail>(
    `/api/build/production/scenes/${encodeURIComponent(sceneId)}`,
  );
}

export function getShot(shotId: string): Promise<BuildShotDetail> {
  return getJson<BuildShotDetail>(
    `/api/build/production/shots/${encodeURIComponent(shotId)}`,
  );
}

export function getPage(pageId: string): Promise<BuildPageDetail> {
  return getJson<BuildPageDetail>(
    `/api/build/production/pages/${encodeURIComponent(pageId)}`,
  );
}

export function listAssets(): Promise<BuildAssetSummary[]> {
  return getJson<BuildAssetSummary[]>("/api/build/production/assets");
}

export function getAsset(assetId: string): Promise<BuildAssetDetail> {
  return getJson<BuildAssetDetail>(
    `/api/build/production/assets/${encodeURIComponent(assetId)}`,
  );
}

export function listLessons(): Promise<BuildLessonSummary[]> {
  return getJson<BuildLessonSummary[]>("/api/build/lessons");
}

export function getLesson(lessonId: string): Promise<BuildLessonDetail> {
  return getJson<BuildLessonDetail>(
    `/api/build/lessons/${encodeURIComponent(lessonId)}`,
  );
}

export function getFullGraph(): Promise<FullGraphResponse> {
  return getJson<FullGraphResponse>("/api/build/graph");
}

export function getBuildHistory(
  limit = 50,
): Promise<BuildHistoryEntry[]> {
  return getJson<BuildHistoryEntry[]>("/api/build/history", { limit });
}

export function compareBuildHistory(
  fromId: string,
  toId: string,
): Promise<BuildHistoryComparison> {
  return getJson<BuildHistoryComparison>("/api/build/history/compare", {
    from_id: fromId,
    to_id: toId,
  });
}

export function listCanonRevisions(
  limit = 30,
): Promise<CanonRevision[]> {
  return getJson<CanonRevision[]>("/api/build/canon-revisions", { limit });
}

export function getCanonDiff(
  fromRef: string,
  toRef = "HEAD",
): Promise<CanonDiffResponse> {
  return getJson<CanonDiffResponse>("/api/build/canon-diff", {
    from_ref: fromRef,
    to_ref: toRef,
  });
}
