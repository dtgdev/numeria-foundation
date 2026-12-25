import type { CanonDiagnostic } from "./api/canon-diagnostic";
import { recordCanonDiagnostic } from "./diagnostics/canonDiagnostics";
import { extractErrorMessage } from "./api/httpError";

export type { CanonDiagnostic };

export interface CanonSummary {
  entities: number;
  relationships: number;
  entity_types: Record<string, number>;
  relationship_types: Record<string, number>;
}

export interface CanonEntity {
  id: string;
  type: string;
  name: string;
  path: string;
  data: Record<string, unknown>;
}

export interface CanonRelationship {
  id: string;
  type: string;
  source: string;
  target: string;
  path: string;
  data: Record<string, unknown>;
}

export interface EntityNeighbors {
  entity_id: string;
  neighbors: CanonEntity[];
  relationships: CanonRelationship[];
}

export interface CharacterDraft {
  name: string;
  nickname?: string;
  role: string;
  summary: string;
  personality: string[];
  power: string;
  educational_mission: string;
  color_theme?: string;
  artwork_prompt?: string;
}

export interface CharacterValidationResult {
  valid: boolean;
  errors: string[];
  warnings: string[];
  proposed_id: string | null;
  proposed_path: string | null;
  diagnostics: CanonDiagnostic[];
}

export interface PublishedCharacter {
  id: string;
  name: string;
  path: string;
  message: string;
}

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://localhost:8001";

/** Canon-Safe Story Workspace (plan rev 4, D2): the backend answers
 * 409 `ambiguous_id` when more than one entity file declares the
 * requested id. Surfaced as its own error -- never retried, never
 * resolved to one of the files. */
export interface AmbiguousIdDetail {
  code: "ambiguous_id";
  id: string;
  message: string;
  paths: string[];
}

export class AmbiguousIdError extends Error {
  readonly detail: AmbiguousIdDetail;

  constructor(detail: AmbiguousIdDetail) {
    super(
      `Duplicate ID: ${detail.id} is declared by ${detail.paths.length} files (${detail.paths.join(", ")}). It will not be opened until the duplicate is resolved.`,
    );
    this.name = "AmbiguousIdError";
    this.detail = detail;
  }
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`);

  if (response.status === 409) {
    const body = (await response.json().catch(() => null)) as
      | { detail?: Partial<AmbiguousIdDetail> }
      | null;
    const detail = body?.detail;
    if (detail?.code === "ambiguous_id" && typeof detail.id === "string") {
      recordCanonDiagnostic("ambiguous_id", [detail.id], "http_409");
      throw new AmbiguousIdError({
        code: "ambiguous_id",
        id: detail.id,
        message: detail.message ?? "",
        paths: Array.isArray(detail.paths) ? detail.paths : [],
      });
    }
  }

  if (!response.ok) {
    // Path only (no bodies, no story content).
    recordCanonDiagnostic("entity_load_failed", [], `http_${response.status} ${path.split("?")[0]}`);
    throw new Error(
      `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return response.json() as Promise<T>;
}

export function getSummary(): Promise<CanonSummary> {
  return getJson<CanonSummary>("/api/graph/summary");
}

/** POST /api/graph/refresh -- forces the backend's in-memory Canon
 * graph (an `lru_cache(maxsize=1)` in `GraphService`, populated once
 * per process and otherwise only invalidated by Studio's own creator/
 * write endpoints) to re-parse every `knowledge/**\/entity.yaml` from
 * disk. Needed because most of this project's real Canon content is
 * authored by directly editing YAML (not through a Studio creator
 * dialog) -- content added that way is invisible to a running Studio
 * session until this is called, or the backend process restarts. */
export function refreshGraph(): Promise<CanonSummary> {
  return fetch(`${API_BASE_URL}/api/graph/refresh`, {
    method: "POST",
  }).then((response) => {
    if (!response.ok) {
      throw new Error(
        `Request failed: ${response.status} ${response.statusText}`,
      );
    }

    return response.json() as Promise<CanonSummary>;
  });
}

export function getEntities(): Promise<CanonEntity[]> {
  return getJson<CanonEntity[]>("/api/graph/entities");
}

/** Read-only Canon integrity report (plan rev 4, Phase 1). */
export interface CanonLoadIssue {
  path: string;
  category: "unreadable" | "malformed" | "missing_id" | "missing_endpoint" | string;
  message: string;
}

export interface CanonIntegrity {
  load_issues: CanonLoadIssue[];
  duplicate_ids: { id: string; paths: string[] }[];
  id_path_mismatches: { id: string; path: string; directory_id: string }[];
  duplicate_relationships: {
    type: string;
    source: string;
    target: string;
    relationship_ids: string[];
    paths: string[];
  }[];
  multiple_productions: { book_id: string; production_ids: string[] }[];
}

export function getIntegrity(): Promise<CanonIntegrity> {
  return getJson<CanonIntegrity>("/api/graph/integrity");
}

export function getEntityNeighbors(
  entityId: string,
): Promise<EntityNeighbors> {
  return getJson<EntityNeighbors>(
    `/api/graph/entity/${encodeURIComponent(entityId)}/neighbors`,
  );
}

export function getRelationships(
  relationshipType?: string,
): Promise<CanonRelationship[]> {
  const query = relationshipType
    ? `?type=${encodeURIComponent(relationshipType)}`
    : "";

  return getJson<CanonRelationship[]>(
    `/api/graph/relationships${query}`,
  );
}

export async function validateCharacter(
  draft: CharacterDraft,
): Promise<CharacterValidationResult> {
  const response = await fetch(
    `${API_BASE_URL}/api/creator/characters/validate`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(draft),
    },
  );

  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as unknown;
    throw new Error(extractErrorMessage(payload, response));
  }

  return response.json() as Promise<CharacterValidationResult>;
}

export async function publishCharacter(
  draft: CharacterDraft,
): Promise<PublishedCharacter> {
  const response = await fetch(
    `${API_BASE_URL}/api/creator/characters/publish`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(draft),
    },
  );

  const payload = (await response.json().catch(() => null)) as unknown;

  if (!response.ok) {
    // F1: integrity errors carry an object `detail`; passing it straight
    // to `new Error()` showed "[object Object]".
    throw new Error(extractErrorMessage(payload, response));
  }

  return payload as PublishedCharacter;
}
