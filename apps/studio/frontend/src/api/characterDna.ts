/** Client for `/api/character-dna` (v2.7.1 -- "Character DNA Studio
 * UI"). Mirrors `api/characterAppearance.ts`'s fetch-wrapper
 * convention field-for-field. Every type here matches a real
 * `app.models.character_dna` Pydantic model -- never invents a shape
 * the backend doesn't actually return. */

const API_BASE_URL = "http://127.0.0.1:8001";

async function request<TResponse>(
  path: string,
  init?: RequestInit,
): Promise<TResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  if (response.status === 204) {
    return null as TResponse;
  }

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

export interface CharacterOption {
  id: string;
  name: string;
}

export interface CanonIdentityFields {
  canonical_name: string;
  alias: string;
  hero_title: string;
  role: string;
  mathematical_domain: string;
  galaxy: string;
  constellation: string;
  mathematical_symbol: string;
  core_mission: string;
  archetype: string;
}

export interface BiologicalVisualFields {
  species: string;
  gender: string;
  ethnicity: string;
  age_category: string;
  approximate_age: string;
  distinctive_features: string[];
  height: string;
  body_build: string;
  skin_tone: string;
  hair_color: string;
  hair_style: string;
  eye_color: string;
  facial_hair: string;
}

export interface ClothingIdentityFields {
  signature_outfit: string;
  primary_colors: string[];
  secondary_colors: string[];
  footwear: string;
  accessories: string[];
  symbols: string[];
  jewelry: string[];
  cape: string;
  hat: string;
  weapons: string[];
  mathematical_artifact: string;
}

export interface PersonalityDnaFields {
  core_personality: string;
  strengths: string[];
  weaknesses: string[];
  leadership_style: string;
  speech_style: string;
  humor: string;
  emotional_tone: string;
  motivation: string;
  fear: string;
  greatest_goal: string;
}

export interface CharacterDnaGovernedFields {
  name: string;
  character_id: string;
  identity: CanonIdentityFields;
  biological_visual: BiologicalVisualFields;
  clothing: ClothingIdentityFields;
  personality: PersonalityDnaFields;
}

export interface Approval {
  approved_by: string;
  approved_at: string;
  revision: number;
  change_summary: string;
}

export interface LockedField {
  block: string;
  field: string;
  label: string;
  value: string;
}

export interface ExistingDefault {
  id: string;
  name: string;
}

export interface DnaReadiness {
  identity_pct: number;
  appearance_pct: number;
  clothing_pct: number;
  personality_pct: number;
  voice_defaults_status: string;
  generation_ready_pct: number;
  missing: string[];
  next_action: string;
}

export interface DownstreamIntegrationStatus {
  label: string;
  status: "Active" | "Partial" | "Not connected";
  detail: string;
}

export interface CharacterDnaRevisionSummary {
  id: string;
  status: string;
  revision: number;
  is_default: boolean;
  approval: Approval | null;
}

export interface CharacterDnaDetail {
  id: string;
  character_id: string;
  character_name: string;
  status: string;
  is_default: boolean;
  revision: number;
  previous_revision_id: string | null;
  approval: Approval | null;
  fields: CharacterDnaGovernedFields;
  locked_fields: LockedField[];
  identity_locked: boolean;
  validation_warnings: string[];
  existing_default: ExistingDefault | null;
  readiness: DnaReadiness;
  downstream_integration: DownstreamIntegrationStatus[];
  raw_data: Record<string, unknown>;
}

export interface ApprovalDiagnostic {
  code: string;
  message: string;
}

export interface CharacterDnaVocabulary {
  species: string[];
  gender: string[];
  ethnicity: string[];
  age_category: string[];
  // v2.8.0 -- "Character DNA Structured Authoring".
  body_build: string[];
  skin_tone: string[];
  eye_color: string[];
  hair_color: string[];
  hair_style: string[];
  clothing_archetype: string[];
  leadership_style: string[];
  speech_style: string[];
  humor_level: string[];
}

export function listDnaCharacters(): Promise<CharacterOption[]> {
  return request<CharacterOption[]>("/api/character-dna/characters");
}

export function getDnaVocabulary(): Promise<CharacterDnaVocabulary> {
  return request<CharacterDnaVocabulary>("/api/character-dna/vocabulary");
}

/** `null` iff no `CharacterDna` currently resolves for this Character
 * -- the tab's own empty-state trigger. */
export function getDnaForCharacter(
  characterId: string,
): Promise<CharacterDnaDetail | null> {
  return request<CharacterDnaDetail | null>(
    `/api/character-dna/for-character/${characterId}`,
  );
}

export function createCharacterDna(
  characterId: string,
  name?: string,
): Promise<CharacterDnaDetail> {
  return postJson<CharacterDnaDetail>("/api/character-dna", {
    character_id: characterId,
    name: name || null,
  });
}

export function getCharacterDna(dnaId: string): Promise<CharacterDnaDetail> {
  return request<CharacterDnaDetail>(`/api/character-dna/${dnaId}`);
}

export function updateCharacterDna(
  dnaId: string,
  fields: CharacterDnaGovernedFields,
): Promise<CharacterDnaDetail> {
  return patchJson<CharacterDnaDetail>(`/api/character-dna/${dnaId}`, {
    fields,
  });
}

export function validateDnaApproval(
  dnaId: string,
): Promise<ApprovalDiagnostic[]> {
  return request<ApprovalDiagnostic[]>(
    `/api/character-dna/${dnaId}/validate-approval`,
  );
}

export function approveCharacterDna(
  dnaId: string,
  approvedBy: string,
  changeSummary?: string,
  makeDefault?: boolean,
): Promise<CharacterDnaDetail> {
  return postJson<CharacterDnaDetail>(`/api/character-dna/${dnaId}/approve`, {
    approved_by: approvedBy,
    change_summary: changeSummary || null,
    make_default: makeDefault === undefined ? null : makeDefault,
  });
}

export function createDnaRevision(
  dnaId: string,
  reason?: string,
  approvedBy?: string,
): Promise<CharacterDnaDetail> {
  return postJson<CharacterDnaDetail>(
    `/api/character-dna/${dnaId}/create-revision`,
    { reason: reason || null, approved_by: approvedBy || null },
  );
}

export function getDnaHistory(
  dnaId: string,
): Promise<CharacterDnaRevisionSummary[]> {
  return request<CharacterDnaRevisionSummary[]>(
    `/api/character-dna/${dnaId}/history`,
  );
}
