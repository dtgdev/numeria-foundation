/** Client for `/api/scenes/{id}/assist` + `/apply-context`
 * (v4.35.0 -- "Scene Context & Assisted Story Direction"). Mirrors
 * `api/characterDna.ts`'s fetch-wrapper convention. Types match
 * `app.models.scene_context` field-for-field. */
import { extractErrorMessage } from "./httpError";

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://localhost:8001";

export type SceneContextField =
  | "learning.learning_objective"
  | "learning.mathematical_focus"
  | "learning.misconception"
  | "atmosphere"
  | "location"
  /* v4.38.0 -- the manuscript itself (Contextual Writing Workflow). */
  | "draft";

export interface SceneAtmosphereValue {
  time_of_day: string;
  weather: string;
  mood: string[];
}

export interface SceneAssistResponse {
  scene_id: string;
  field: SceneContextField;
  suggestion: string | SceneAtmosphereValue | { id: string };
  based_on: string[];
  /** "ai" proposals must be labeled as AI suggestions; "derived"
   * proposals are deterministic Canon derivations. */
  source: "ai" | "derived";
  model: string | null;
}

export interface SceneContextApplyResponse {
  scene_id: string;
  field: SceneContextField;
  applied: boolean;
  diagnostics: string[];
}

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
    throw new Error(extractErrorMessage(payload, response));
  }
  return payload as TResponse;
}

export function assistSceneField(
  sceneId: string,
  field: SceneContextField,
): Promise<SceneAssistResponse> {
  return request<SceneAssistResponse>(
    `/api/scenes/${sceneId}/assist`,
    { method: "POST", body: JSON.stringify({ field }) },
  );
}

export function applySceneContext(
  sceneId: string,
  field: SceneContextField,
  value: unknown,
): Promise<SceneContextApplyResponse> {
  return request<SceneContextApplyResponse>(
    `/api/scenes/${sceneId}/apply-context`,
    { method: "POST", body: JSON.stringify({ field, value }) },
  );
}
