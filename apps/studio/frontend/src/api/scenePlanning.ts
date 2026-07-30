/** Client for `/api/scene-planning` (v1.6.0 -- "Scene Planning
 * Foundation"). Mirrors `api/compositionBible.ts`/`api/characterAppearance.ts`'s
 * fetch-wrapper convention field-for-field, plus the picker endpoints
 * (`/books`, `/scenes`, `/characters`, `/locations`,
 * `/learning-objectives`, `/concepts`) the Scene Planning Studio's
 * Details form needs to populate its pointer fields, and one call no
 * prior Bible/reference Studio needed: `getStoryTimeline(bookId)`, the
 * resolved, sequence-ordered view every ScenePlan for one Book
 * participates in. */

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
    | { detail?: string };

  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload && payload.detail
        ? String(payload.detail)
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as TResponse;
}

function postJson<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function patchJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: "PATCH", body: JSON.stringify(body) });
}

export interface BookOption {
  id: string;
  title: string;
}

export interface SceneOption {
  id: string;
  name: string;
}

export interface CharacterOption {
  id: string;
  name: string;
}

export interface LocationOption {
  id: string;
  name: string;
}

export interface LearningObjectiveOption {
  id: string;
  name: string;
}

export interface ConceptOption {
  id: string;
  name: string;
}

export interface ScenePlanGovernedFields {
  name: string;
  book_id: string;
  sequence: number;
  purpose: string;
  scene_id: string | null;
  summary: string;
  characters: string[];
  location_id: string | null;
  educational_objectives: string[];
  concepts: string[];
  required_outputs: string[];
  transition: string | null;
  estimated_duration_seconds: number | null;
  notes: string;
}

export interface ScenePlanSummary {
  id: string;
  name: string;
  status: string;
  book_id: string;
  book_title: string;
  sequence: number;
  purpose: string;
  required_outputs: string[];
}

export interface ResolvedScenePlan {
  scene_plan_id: string;
  book_id: string;
  sequence: number;
  name: string;
  purpose: string;
  summary: string;
  scene_id: string | null;
  characters: string[];
  location_id: string | null;
  educational_objectives: string[];
  concepts: string[];
  narrative_beat: string | null;
  required_outputs: string[];
  transition: string | null;
  estimated_duration_seconds: number | null;
  notes: string;
  version: string;
}

export interface ScenePlanDiagnostic {
  severity: string;
  code: string;
  message: string;
}

export interface ScenePlanUsageItem {
  take_id: string;
  take_type: string;
  label: string;
  approval_status: string;
  published: boolean;
}

export interface ScenePlanDetail {
  id: string;
  status: string;
  fields: ScenePlanGovernedFields;
  resolved: ResolvedScenePlan | null;
  resolution_error: string | null;
  diagnostics: ScenePlanDiagnostic[];
  usage: ScenePlanUsageItem[];
}

export interface StoryTimelineEntry {
  scene_plan_id: string;
  sequence: number;
  name: string;
  purpose: string;
  scene_id: string | null;
  narrative_beat: string | null;
  required_outputs: string[];
  transition: string | null;
  estimated_duration_seconds: number | null;
}

export interface StoryTimelineResponse {
  book_id: string;
  book_title: string;
  entries: StoryTimelineEntry[];
  resolution_error: string | null;
}

export function listBooks(): Promise<BookOption[]> {
  return request<BookOption[]>("/api/scene-planning/books");
}

export function listScenes(): Promise<SceneOption[]> {
  return request<SceneOption[]>("/api/scene-planning/scenes");
}

export function listCharacters(): Promise<CharacterOption[]> {
  return request<CharacterOption[]>("/api/scene-planning/characters");
}

export function listLocations(): Promise<LocationOption[]> {
  return request<LocationOption[]>("/api/scene-planning/locations");
}

export function listLearningObjectives(): Promise<LearningObjectiveOption[]> {
  return request<LearningObjectiveOption[]>(
    "/api/scene-planning/learning-objectives",
  );
}

export function listConcepts(): Promise<ConceptOption[]> {
  return request<ConceptOption[]>("/api/scene-planning/concepts");
}

export function listScenePlans(
  bookId?: string | null,
  characterId?: string | null,
): Promise<ScenePlanSummary[]> {
  // v1.7.0 -- "Canon-Governed Character-Scene Selection". `characterId`
  // filters to only the ScenePlans whose linked Scene the Character
  // canonically appears in (resolved server-side from the Canon graph
  // via `KnowledgeQuery.scenes_for_character()` -- never inferred here
  // from names or text). The Artwork Studio's Scene picker is the one
  // caller that passes this; every other `listScenePlans()` call site
  // (Scene Planning Studio's own list view) keeps its old unfiltered
  // behavior by simply not passing it.
  const params = new URLSearchParams();
  if (bookId) params.set("book_id", bookId);
  if (characterId) params.set("character_id", characterId);
  const query = params.toString() ? `?${params.toString()}` : "";
  return request<ScenePlanSummary[]>(`/api/scene-planning/scene-plans${query}`);
}

export function getScenePlan(scenePlanId: string): Promise<ScenePlanDetail> {
  return request<ScenePlanDetail>(`/api/scene-planning/scene-plans/${scenePlanId}`);
}

export function createScenePlan(
  fields: ScenePlanGovernedFields,
): Promise<ScenePlanDetail> {
  return postJson<ScenePlanDetail>("/api/scene-planning/scene-plans", { fields });
}

export function updateScenePlan(
  scenePlanId: string,
  fields: ScenePlanGovernedFields,
): Promise<ScenePlanDetail> {
  return patchJson<ScenePlanDetail>(
    `/api/scene-planning/scene-plans/${scenePlanId}`,
    { fields },
  );
}

export function publishScenePlan(scenePlanId: string): Promise<ScenePlanDetail> {
  return postJson<ScenePlanDetail>(
    `/api/scene-planning/scene-plans/${scenePlanId}/publish`,
  );
}

export function getStoryTimeline(bookId: string): Promise<StoryTimelineResponse> {
  return request<StoryTimelineResponse>(`/api/scene-planning/timeline/${bookId}`);
}
