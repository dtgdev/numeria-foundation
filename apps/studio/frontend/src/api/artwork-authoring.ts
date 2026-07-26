/** Client for `/api/artwork-authoring` (v0.65.0 -- "Canon Authoring
 * Studio"; extended in v0.67.0 -- "Artwork Generation Pipeline").
 * Mirrors `api/voice-authoring.ts`'s fetch-wrapper convention;
 * `attachAsset` is the one endpoint that sends `multipart/form-data`
 * instead of JSON, so it bypasses the shared `request` helper's JSON
 * content-type header.
 *
 * v0.67.0 adds the ArtworkTake generate/approve/reject/publish
 * client functions, mirroring `api/voice-authoring.ts`'s own take
 * functions field-for-field. */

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

export const ARTWORK_CATEGORIES = [
  "turnaround",
  "expression",
  "pose",
  "palette",
  "costume",
  "prop",
] as const;

export type ArtworkCategory = (typeof ARTWORK_CATEGORIES)[number];

export interface CreateArtworkRequest {
  character_id: string;
  category: string;
  name?: string | null;
  source_prompt?: string;
  notes?: string;
  supersedes?: string | null;
}

export interface UpdateArtworkRequest {
  category?: string;
  source_prompt?: string;
  generation_metadata?: Record<string, unknown>;
  notes?: string;
}

export interface PublishedArtwork {
  id: string;
  name: string;
  path: string;
  message: string;
}

export interface ArtworkTakeSummary {
  id: string;
  name: string;
  approval_status: string;
  published: boolean;
  image: {
    path?: string;
    format?: string;
    width?: number;
    height?: number;
    file_size_bytes?: number;
  };
  validation: {
    passed?: boolean;
    format_ok?: boolean;
    dimensions_ok?: boolean;
    file_integrity_ok?: boolean;
    reasons?: string[];
  };
  generation: Record<string, unknown>;
  notes: string;
}

export interface ArtworkDetail {
  id: string;
  name: string;
  character_id: string | null;
  category: string;
  approval_status: string;
  portrait_slot: boolean;
  source_prompt: string;
  generation_metadata: Record<string, unknown>;
  supersedes: string | null;
  image_path: string;
  notes: string;
  takes: ArtworkTakeSummary[];
  published_take_id: string | null;
}

export interface GenerateArtworkResponse {
  take_id: string;
  image_path: string;
  width: number;
  height: number;
  validation_passed: boolean;
  validation_reasons: string[];
}

export interface ArtworkTakeActionResponse {
  id: string;
  approval_status: string;
  published: boolean;
  message: string;
}

export interface ArtworkActionResponse {
  id: string;
  approval_status: string;
  portrait_slot: boolean;
  message: string;
}

export interface AttachAssetResponse {
  id: string;
  image_path: string;
  message: string;
}

export function createArtwork(
  request: CreateArtworkRequest,
): Promise<PublishedArtwork> {
  return postJson<PublishedArtwork>("/api/artwork-authoring/artwork", request);
}

export function getArtwork(artworkId: string): Promise<ArtworkDetail> {
  return request<ArtworkDetail>(`/api/artwork-authoring/artwork/${artworkId}`, {
    method: "GET",
  });
}

export function updateArtwork(
  artworkId: string,
  update: UpdateArtworkRequest,
): Promise<ArtworkDetail> {
  return patchJson<ArtworkDetail>(
    `/api/artwork-authoring/artwork/${artworkId}`,
    update,
  );
}

export async function attachAsset(
  artworkId: string,
  file: File,
): Promise<AttachAssetResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(
    `${API_BASE_URL}/api/artwork-authoring/artwork/${artworkId}/asset`,
    { method: "POST", body: formData },
  );

  const payload = (await response.json()) as
    | AttachAssetResponse
    | { detail?: string };

  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload && payload.detail
        ? String(payload.detail)
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as AttachAssetResponse;
}

export function approveArtwork(
  artworkId: string,
): Promise<ArtworkActionResponse> {
  return postJson<ArtworkActionResponse>(
    `/api/artwork-authoring/artwork/${artworkId}/approve`,
  );
}

export function rejectArtwork(
  artworkId: string,
  reason = "",
): Promise<ArtworkActionResponse> {
  return postJson<ArtworkActionResponse>(
    `/api/artwork-authoring/artwork/${artworkId}/reject`,
    { reason },
  );
}

export function setPortraitSlot(
  artworkId: string,
  enabled: boolean,
): Promise<ArtworkActionResponse> {
  return postJson<ArtworkActionResponse>(
    `/api/artwork-authoring/artwork/${artworkId}/portrait-slot`,
    { enabled },
  );
}

export function generateArtwork(
  artworkId: string,
): Promise<GenerateArtworkResponse> {
  return postJson<GenerateArtworkResponse>(
    `/api/artwork-authoring/artwork/${artworkId}/generate`,
  );
}

export function approveArtworkTake(
  takeId: string,
): Promise<ArtworkTakeActionResponse> {
  return postJson<ArtworkTakeActionResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/approve`,
  );
}

export function rejectArtworkTake(
  takeId: string,
  reason = "",
): Promise<ArtworkTakeActionResponse> {
  return postJson<ArtworkTakeActionResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/reject`,
    { reason },
  );
}

export function publishArtworkTake(
  takeId: string,
): Promise<ArtworkTakeActionResponse> {
  return postJson<ArtworkTakeActionResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/publish`,
  );
}
