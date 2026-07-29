/** Client for `/api/character-reference-set` (v1.5.0 -- "Character
 * Reference Set Foundation"). Mirrors `api/characterAppearance.ts`'s
 * fetch-wrapper convention field-for-field. Two extra reads
 * (`listRoles`, `listPublishedTakes`) a governed-list-of-pointers
 * record needs that a flat-fields Bible doesn't -- they power the
 * Studio's role/take pickers, never hand-duplicated client-side
 * vocabulary. */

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

export interface CharacterOption {
  id: string;
  name: string;
}

export interface PublishedTakeOption {
  take_id: string;
  label: string;
  artwork_id: string;
  character_id: string;
  checksum: string;
  has_checksum: boolean;
}

export interface ReferenceEntry {
  role: string;
  artwork_take_id: string;
  checksum: string;
  take_label: string;
  published: boolean;
}

export interface CharacterReferenceSetGovernedFields {
  name: string;
  character_id: string;
  is_active: boolean;
  references: ReferenceEntry[];
}

export interface CharacterReferenceSetSummary {
  id: string;
  name: string;
  status: string;
  character_id: string;
  character_name: string;
  is_active: boolean;
  is_effective_active: boolean;
}

export interface ResolvedReferenceAsset {
  role: string;
  artwork_take_id: string;
  checksum: string;
  image_path: string;
}

export interface ResolvedReferenceSet {
  reference_set_id: string;
  character_id: string;
  name: string;
  references: ResolvedReferenceAsset[];
  version: string;
}

export interface CharacterReferenceSetUsageItem {
  take_id: string;
  label: string;
  approval_status: string;
  published: boolean;
}

export interface CharacterReferenceSetDetail {
  id: string;
  status: string;
  is_active: boolean;
  is_effective_active: boolean;
  fields: CharacterReferenceSetGovernedFields;
  resolved: ResolvedReferenceSet | null;
  resolution_error: string | null;
  validation_warnings: string[];
  usage: CharacterReferenceSetUsageItem[];
}

export function listCharacters(): Promise<CharacterOption[]> {
  return request<CharacterOption[]>("/api/character-reference-set/characters");
}

export function listRoles(): Promise<string[]> {
  return request<string[]>("/api/character-reference-set/roles");
}

export function listPublishedTakes(characterId?: string): Promise<PublishedTakeOption[]> {
  const query = characterId ? `?character_id=${encodeURIComponent(characterId)}` : "";
  return request<PublishedTakeOption[]>(`/api/character-reference-set/published-takes${query}`);
}

export function listCharacterReferenceSets(): Promise<CharacterReferenceSetSummary[]> {
  return request<CharacterReferenceSetSummary[]>(
    "/api/character-reference-set/reference-sets",
  );
}

export function getCharacterReferenceSet(
  referenceSetId: string,
): Promise<CharacterReferenceSetDetail> {
  return request<CharacterReferenceSetDetail>(
    `/api/character-reference-set/reference-sets/${referenceSetId}`,
  );
}

export function createCharacterReferenceSet(
  fields: CharacterReferenceSetGovernedFields,
): Promise<CharacterReferenceSetDetail> {
  return postJson<CharacterReferenceSetDetail>(
    "/api/character-reference-set/reference-sets",
    { fields },
  );
}

export function updateCharacterReferenceSet(
  referenceSetId: string,
  fields: CharacterReferenceSetGovernedFields,
): Promise<CharacterReferenceSetDetail> {
  return patchJson<CharacterReferenceSetDetail>(
    `/api/character-reference-set/reference-sets/${referenceSetId}`,
    { fields },
  );
}

export function publishCharacterReferenceSet(
  referenceSetId: string,
): Promise<CharacterReferenceSetDetail> {
  return postJson<CharacterReferenceSetDetail>(
    `/api/character-reference-set/reference-sets/${referenceSetId}/publish`,
  );
}
