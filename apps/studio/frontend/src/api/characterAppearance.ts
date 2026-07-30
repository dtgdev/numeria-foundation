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
  //  v1.9.0 -- "Character Diversity Attributes" (extension). Two more
  //  closed-vocabulary sub-fields.
  eye_shape: string;
  age_range: string;
  //  v1.9.0 -- open freeform sub-fields.
  hair_style: string;
  hair_length: string;
  nose_profile: string;
  lips: string;
  jaw_shape: string;
  cheekbones: string;
  freckles: string;
  facial_hair: string;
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
  //  v1.9.0 -- "Character Diversity Attributes" (extension).
  eye_shape: string | null;
  age_range: string | null;
  hair_style: string | null;
  hair_length: string | null;
  nose_profile: string | null;
  lips: string | null;
  jaw_shape: string | null;
  cheekbones: string | null;
  freckles: string | null;
  facial_hair: string | null;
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

//  v1.8.0 -- "Character Appearance Approval & Publishing Workflow".
export interface Approval {
  approved_by: string;
  approved_at: string;
  revision: number;
  change_summary: string;
}

export interface ApprovalDiagnostic {
  code: string;
  message: string;
}

export interface CharacterAppearanceRevisionSummary {
  id: string;
  status: string;
  revision: number;
  is_default: boolean;
  approval: Approval | null;
}

//  v1.8.1 -- "Approve & Publish / Replace Default" (AC-12). The
//  Character's *other* current CANON default, surfaced on a DRAFT's
//  detail response only when approving it would need a replace-
//  default decision. `null` means no decision is needed -- either
//  there's no existing default yet (AC-11 applies automatically), or
//  the prompt simply isn't relevant to this record.
export interface ExistingDefault {
  id: string;
  name: string;
}

export interface CharacterAppearanceDetail {
  id: string;
  status: string;
  is_default: boolean;
  revision: number;
  previous_revision_id: string | null;
  approval: Approval | null;
  fields: CharacterAppearanceGovernedFields;
  resolved: ResolvedAppearance | null;
  resolution_error: string | null;
  validation_warnings: string[];
  usage: CharacterAppearanceUsageItem[];
  identity_lock: IdentityLock | null;
  existing_default: ExistingDefault | null;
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

//  v1.8.0 -- "Character Appearance Approval & Publishing Workflow".
//  Replaces the old, unvalidated `publishCharacterAppearance()`
//  shortcut with the real Draft -> Approve -> CANON lifecycle: an
//  Approve action that validates first and writes an audit trail, a
//  Create Revision action that's the only way to edit an already-
//  CANON record, and a read-only version history.

export function validateAppearanceApproval(
  appearanceId: string,
): Promise<ApprovalDiagnostic[]> {
  return request<ApprovalDiagnostic[]>(
    `/api/character-appearance/appearances/${appearanceId}/validate-approval`,
  );
}

export function approveCharacterAppearance(
  appearanceId: string,
  approvedBy: string,
  changeSummary?: string,
  makeDefault?: boolean,
): Promise<CharacterAppearanceDetail> {
  return postJson<CharacterAppearanceDetail>(
    `/api/character-appearance/appearances/${appearanceId}/approve`,
    {
      approved_by: approvedBy,
      change_summary: changeSummary || null,
      make_default: makeDefault === undefined ? null : makeDefault,
    },
  );
}

export function createAppearanceRevision(
  appearanceId: string,
): Promise<CharacterAppearanceDetail> {
  return postJson<CharacterAppearanceDetail>(
    `/api/character-appearance/appearances/${appearanceId}/create-revision`,
  );
}

export function getAppearanceHistory(
  appearanceId: string,
): Promise<CharacterAppearanceRevisionSummary[]> {
  return request<CharacterAppearanceRevisionSummary[]>(
    `/api/character-appearance/appearances/${appearanceId}/history`,
  );
}
