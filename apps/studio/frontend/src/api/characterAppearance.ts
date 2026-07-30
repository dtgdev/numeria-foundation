/** Client for `/api/character-appearance` (v1.2.0 -- "Character
 * Appearance Bible"). Mirrors `api/artworkStyle.ts`'s fetch-wrapper
 * convention field-for-field. No image-generation call lives here --
 * that stays on `api/artwork-authoring.ts`, unchanged. */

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

export interface DiversityAttributesFields {
  hair_texture: string;
  body_type: string;
  disability_traits: string[];
  cultural_signifiers: string[];
}

export interface CharacterAppearanceGovernedFields {
  name: string;
  character_id: string;
  hair: string;
  eyes: string;
  face_shape: string;
  build: string;
  height: string;
  skin_tone: string;
  smile: string;
  expression_range: string[];
  accessories: string[];
  forbidden: string[];
  description: string | null;
  diversity_attributes: DiversityAttributesFields;
}

export interface CharacterOption {
  id: string;
  name: string;
}

export interface CharacterAppearanceSummary {
  id: string;
  name: string;
  status: string;
  character_id: string;
  character_name: string;
  is_default: boolean;
}

export interface ResolvedDiversityAttributes {
  hair_texture: string | null;
  body_type: string | null;
  disability_traits: string[];
  cultural_signifiers: string[];
}

export interface ResolvedAppearance {
  appearance_id: string;
  character_id: string;
  name: string;
  hair: string;
  eyes: string;
  face_shape: string;
  build: string;
  height: string;
  skin_tone: string;
  smile: string;
  expression_range: string[];
  accessories: string[];
  forbidden: string[];
  description: string | null;
  version: string;
  diversity: ResolvedDiversityAttributes | null;
}

export interface IdentityLock {
  locked: boolean;
  checksum: string;
  locked_at: string;
  locked_by_take_id: string;
}

export interface CharacterAppearanceVocabulary {
  fields: Record<string, string[]>;
}

export interface CharacterAppearanceUsageItem {
  take_id: string;
  label: string;
  approval_status: string;
  published: boolean;
}

export interface CharacterAppearanceDetail {
  id: string;
  status: string;
  is_default: boolean;
  fields: CharacterAppearanceGovernedFields;
  resolved: ResolvedAppearance | null;
  resolution_error: string | null;
  validation_warnings: string[];
  usage: CharacterAppearanceUsageItem[];
  identity_lock: IdentityLock | null;
}

export function listCharacters(): Promise<CharacterOption[]> {
  return request<CharacterOption[]>("/api/character-appearance/characters");
}

export function listCharacterAppearances(): Promise<CharacterAppearanceSummary[]> {
  return request<CharacterAppearanceSummary[]>(
    "/api/character-appearance/appearances",
  );
}

export function getCharacterAppearanceVocabulary(): Promise<CharacterAppearanceVocabulary> {
  return request<CharacterAppearanceVocabulary>(
    "/api/character-appearance/vocabulary",
  );
}

export function getCharacterAppearance(
  appearanceId: string,
): Promise<CharacterAppearanceDetail> {
  return request<CharacterAppearanceDetail>(
    `/api/character-appearance/appearances/${appearanceId}`,
  );
}

export function createCharacterAppearance(
  fields: CharacterAppearanceGovernedFields,
): Promise<CharacterAppearanceDetail> {
  return postJson<CharacterAppearanceDetail>(
    "/api/character-appearance/appearances",
    { fields },
  );
}

export function updateCharacterAppearance(
  appearanceId: string,
  fields: CharacterAppearanceGovernedFields,
): Promise<CharacterAppearanceDetail> {
  return patchJson<CharacterAppearanceDetail>(
    `/api/character-appearance/appearances/${appearanceId}`,
    { fields },
  );
}

export function publishCharacterAppearance(
  appearanceId: string,
): Promise<CharacterAppearanceDetail> {
  return postJson<CharacterAppearanceDetail>(
    `/api/character-appearance/appearances/${appearanceId}/publish`,
  );
}
