/** Client for `/api/characters/{id}/identity` +
 * `/api/characters/identity/vocabulary` (v4.39.0 -- "Hero Identity
 * Studio"). Types match `app.models.hero_identity`
 * field-for-field. */
import { extractErrorMessage } from "./httpError";

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://localhost:8001";

export type HeroIdentityField =
  | "title"
  | "role"
  | "species"
  | "age_range"
  | "galaxy"
  | "presence.motto";

export interface HeroIdentityApplyResponse {
  character_id: string;
  field: HeroIdentityField;
  applied: boolean;
  diagnostics: string[];
}

export interface HeroIdentityVocabulary {
  age_ranges: string[];
  galaxies: string[];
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

export function getIdentityVocabulary(): Promise<HeroIdentityVocabulary> {
  return request<HeroIdentityVocabulary>(
    "/api/characters/identity/vocabulary",
  );
}

export function applyHeroIdentity(
  characterId: string,
  field: HeroIdentityField,
  value: string,
): Promise<HeroIdentityApplyResponse> {
  return request<HeroIdentityApplyResponse>(
    `/api/characters/${characterId}/identity`,
    { method: "POST", body: JSON.stringify({ field, value }) },
  );
}
