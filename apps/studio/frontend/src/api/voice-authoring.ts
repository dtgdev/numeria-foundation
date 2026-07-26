/** Client for `/api/voice-authoring` (v0.65.0 -- "Canon Authoring
 * Studio"). Mirrors `api/concepts.ts`'s `postJson` fetch-wrapper
 * convention, extended with `getJson`/`patchJson` for the read and
 * partial-update endpoints this surface also needs. */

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

function getJson<T>(path: string): Promise<T> {
  return request<T>(path, { method: "GET" });
}

function postJson<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function putJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: "PUT", body: JSON.stringify(body) });
}

function patchJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: "PATCH", body: JSON.stringify(body) });
}

export interface VoiceBlock {
  archetype: string;
  age_impression: string;
  energy: string;
  pace: string;
  warmth: string;
  signature_line: string;
  pronunciation_notes: string[];
  sample_script: string;
}

export interface CreateVoiceLineRequest {
  character_id: string;
  name?: string | null;
  script: string;
  fallback_text: string;
}

export interface UpdateVoiceLineRequest {
  script?: string;
  fallback_text?: string;
  notes?: string;
  line_slot?: boolean;
  approval_status?: "draft" | "approved";
}

export interface PublishedVoiceLine {
  id: string;
  name: string;
  path: string;
  message: string;
}

export interface VoiceTakeSummary {
  id: string;
  name: string;
  approval_status: string;
  published: boolean;
  audio: Record<string, unknown>;
  validation: {
    passed?: boolean;
    format_ok?: boolean;
    sample_rate_ok?: boolean;
    duration_ok?: boolean;
    reasons?: string[];
  };
  generation: Record<string, unknown>;
  notes: string;
}

export interface VoiceLineDetail {
  id: string;
  name: string;
  character_id: string | null;
  approval_status: string;
  line_slot: boolean;
  script: string;
  fallback_text: string;
  provenance: Record<string, unknown>;
  supersedes: string | null;
  audio_path: string;
  notes: string;
  takes: VoiceTakeSummary[];
  published_take_id: string | null;
}

export interface GenerateAudioResponse {
  take_id: string;
  audio_path: string;
  duration_seconds: number;
  validation_passed: boolean;
  validation_reasons: string[];
}

export interface TakeActionResponse {
  id: string;
  approval_status: string;
  published: boolean;
  message: string;
}

export function getVoiceBlock(characterId: string): Promise<VoiceBlock> {
  return getJson<VoiceBlock>(
    `/api/voice-authoring/characters/${characterId}/voice`,
  );
}

export function updateVoiceBlock(
  characterId: string,
  block: VoiceBlock,
): Promise<VoiceBlock> {
  return putJson<VoiceBlock>(
    `/api/voice-authoring/characters/${characterId}/voice`,
    block,
  );
}

export function createVoiceLine(
  request: CreateVoiceLineRequest,
): Promise<PublishedVoiceLine> {
  return postJson<PublishedVoiceLine>(
    "/api/voice-authoring/voice-lines",
    request,
  );
}

export function getVoiceLine(voiceLineId: string): Promise<VoiceLineDetail> {
  return getJson<VoiceLineDetail>(
    `/api/voice-authoring/voice-lines/${voiceLineId}`,
  );
}

export function updateVoiceLine(
  voiceLineId: string,
  update: UpdateVoiceLineRequest,
): Promise<VoiceLineDetail> {
  return patchJson<VoiceLineDetail>(
    `/api/voice-authoring/voice-lines/${voiceLineId}`,
    update,
  );
}

export function generateVoiceAudio(
  voiceLineId: string,
): Promise<GenerateAudioResponse> {
  return postJson<GenerateAudioResponse>(
    `/api/voice-authoring/voice-lines/${voiceLineId}/generate`,
  );
}

export function approveTake(takeId: string): Promise<TakeActionResponse> {
  return postJson<TakeActionResponse>(
    `/api/voice-authoring/takes/${takeId}/approve`,
  );
}

export function rejectTake(
  takeId: string,
  reason = "",
): Promise<TakeActionResponse> {
  return postJson<TakeActionResponse>(
    `/api/voice-authoring/takes/${takeId}/reject`,
    { reason },
  );
}

export function publishTake(takeId: string): Promise<TakeActionResponse> {
  return postJson<TakeActionResponse>(
    `/api/voice-authoring/takes/${takeId}/publish`,
  );
}
