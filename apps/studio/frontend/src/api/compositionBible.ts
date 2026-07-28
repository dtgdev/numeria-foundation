/** Client for `/api/composition-bible` (v1.3.0 -- "Composition Bible
 * Foundation"). Mirrors `api/artworkStyle.ts`/`api/characterAppearance.ts`'s
 * fetch-wrapper convention field-for-field. Also exposes
 * `getCompositionVocabulary()`, which reads the single authoritative
 * controlled-vocabulary source backing every dropdown/multi-select
 * control `CompositionBibleStudio.tsx` renders -- never a hand-
 * maintained TypeScript copy (the v1.3.0 spec's own "Python and
 * TypeScript do not rely on separately hand-maintained vocabulary
 * lists" requirement). No image-generation call lives here -- that
 * stays on `api/artwork-authoring.ts`, unchanged. */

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

export interface CompositionBibleGovernedFields {
  name: string;
  is_default: boolean;
  camera_distance: string;
  camera_angle: string;
  subject_placement: string;
  reading_direction: string;
  focus_strategy: string;
  background_complexity: string;
  foreground_density: string;
  negative_space: string;
  visual_emphasis: string;
  page_orientation: string;
  text_safe_area: string;
  horizon_position: string;
  depth_layers: string[];
  target_use: string[];
  description: string | null;
}

export interface CompositionBibleSummary {
  id: string;
  name: string;
  status: string;
  is_default: boolean;
}

export interface ResolvedCompositionBible {
  composition_bible_id: string;
  name: string;
  camera_distance: string;
  camera_angle: string;
  subject_placement: string;
  reading_direction: string;
  focus_strategy: string;
  background_complexity: string;
  foreground_density: string;
  negative_space: string;
  visual_emphasis: string;
  page_orientation: string;
  text_safe_area: string;
  horizon_position: string;
  depth_layers: string[];
  target_use: string[];
  version: string;
}

export interface CompositionBibleUsageItem {
  take_id: string;
  label: string;
  approval_status: string;
  published: boolean;
}

export interface CompositionBibleDetail {
  id: string;
  status: string;
  is_default: boolean;
  fields: CompositionBibleGovernedFields;
  resolved: ResolvedCompositionBible | null;
  resolution_error: string | null;
  validation_warnings: string[];
  usage: CompositionBibleUsageItem[];
}

export interface CompositionVocabulary {
  fields: Record<string, string[]>;
}

export function getCompositionVocabulary(): Promise<CompositionVocabulary> {
  return request<CompositionVocabulary>("/api/composition-bible/vocabulary");
}

export function listCompositionBibles(): Promise<CompositionBibleSummary[]> {
  return request<CompositionBibleSummary[]>(
    "/api/composition-bible/composition-bibles",
  );
}

export function getCompositionBible(
  compositionBibleId: string,
): Promise<CompositionBibleDetail> {
  return request<CompositionBibleDetail>(
    `/api/composition-bible/composition-bibles/${compositionBibleId}`,
  );
}

export function createCompositionBible(
  fields: CompositionBibleGovernedFields,
): Promise<CompositionBibleDetail> {
  return postJson<CompositionBibleDetail>(
    "/api/composition-bible/composition-bibles",
    { fields },
  );
}

export function updateCompositionBible(
  compositionBibleId: string,
  fields: CompositionBibleGovernedFields,
): Promise<CompositionBibleDetail> {
  return patchJson<CompositionBibleDetail>(
    `/api/composition-bible/composition-bibles/${compositionBibleId}`,
    { fields },
  );
}

export function publishCompositionBible(
  compositionBibleId: string,
): Promise<CompositionBibleDetail> {
  return postJson<CompositionBibleDetail>(
    `/api/composition-bible/composition-bibles/${compositionBibleId}/publish`,
  );
}
