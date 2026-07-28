/** Client for `/api/quality-profile` (v1.4.0 -- "Artwork Quality Gate
 * Foundation"). Mirrors `api/compositionBible.ts`'s fetch-wrapper
 * convention field-for-field. Also exposes `getQualityFormats()`,
 * which reads the single authoritative list of output formats
 * generation-time validation actually supports (`SUPPORTED_FORMATS`)
 * -- never a hand-maintained TypeScript copy. Per-take re-evaluation
 * (`POST /api/artwork-authoring/artwork-takes/{id}/evaluate-quality`)
 * stays on `api/artwork-authoring.ts`, unchanged -- this client is
 * Quality Profile CRUD/preview only. */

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

export interface QualityProfileGovernedFields {
  name: string;
  is_default: boolean;
  minimum_width: number;
  minimum_height: number;
  allowed_formats: string[];
  require_style_bible: boolean;
  require_appearance_bible: boolean;
  require_composition_bible: boolean;
  require_prompt_checksum: boolean;
  require_output_checksum: boolean;
}

export interface QualityProfileSummary {
  id: string;
  name: string;
  status: string;
  is_default: boolean;
}

export interface ResolvedArtworkQualityProfile {
  quality_profile_id: string;
  name: string;
  minimum_width: number;
  minimum_height: number;
  allowed_formats: string[];
  require_style_bible: boolean;
  require_appearance_bible: boolean;
  require_composition_bible: boolean;
  require_prompt_checksum: boolean;
  require_output_checksum: boolean;
  version: string;
}

export interface QualityProfileUsageItem {
  take_id: string;
  label: string;
  status: string;
  evaluated_at: string | null;
}

export interface QualityProfileDetail {
  id: string;
  status: string;
  is_default: boolean;
  fields: QualityProfileGovernedFields;
  resolved: ResolvedArtworkQualityProfile | null;
  resolution_error: string | null;
  validation_warnings: string[];
  usage: QualityProfileUsageItem[];
}

export interface QualityFormatsResponse {
  formats: string[];
}

export function getQualityFormats(): Promise<QualityFormatsResponse> {
  return request<QualityFormatsResponse>("/api/quality-profile/formats");
}

export function listQualityProfiles(): Promise<QualityProfileSummary[]> {
  return request<QualityProfileSummary[]>(
    "/api/quality-profile/quality-profiles",
  );
}

export function getQualityProfile(
  qualityProfileId: string,
): Promise<QualityProfileDetail> {
  return request<QualityProfileDetail>(
    `/api/quality-profile/quality-profiles/${qualityProfileId}`,
  );
}

export function createQualityProfile(
  fields: QualityProfileGovernedFields,
): Promise<QualityProfileDetail> {
  return postJson<QualityProfileDetail>(
    "/api/quality-profile/quality-profiles",
    { fields },
  );
}

export function updateQualityProfile(
  qualityProfileId: string,
  fields: QualityProfileGovernedFields,
): Promise<QualityProfileDetail> {
  return patchJson<QualityProfileDetail>(
    `/api/quality-profile/quality-profiles/${qualityProfileId}`,
    { fields },
  );
}

export function publishQualityProfile(
  qualityProfileId: string,
): Promise<QualityProfileDetail> {
  return postJson<QualityProfileDetail>(
    `/api/quality-profile/quality-profiles/${qualityProfileId}/publish`,
  );
}
