/** Client for `/api/production-studio` (v0.85.0 -- "Production
 * Foundation"). Mirrors `api/animationStudio.ts`'s fetch-wrapper
 * convention.
 *
 * Deliberately no GET for a Production's own authored fields (id/
 * name/book) -- already visible client-side through `entities`, the
 * full Canon graph `useStudio()` loads once for the whole app (the
 * same "no new endpoint needed, the graph already has it" shape
 * `BookStudio`/`AnimationStudio` established). This client covers
 * only what the server genuinely needs to do: author a Production,
 * and resolve its Story/Artwork/Voice/Animation status -- a live
 * computation over three other pipelines, not a stored field.
 */
import { extractErrorMessage } from "./httpError";

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://127.0.0.1:8001";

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
    | { detail?: string | { message?: string } };

  if (!response.ok) {
    throw new Error(extractErrorMessage(payload, response));
  }

  return payload as TResponse;
}

export interface ProductionSummary {
  id: string;
  name: string;
  book_id: string;
  /** canon-write-integrity G2: set when the Book already had a Production. */
  warnings?: string[];
}

export interface ProductionDiagnostic {
  severity: string;
  code: string;
  message: string;
}

export interface ProductionStageStatus {
  name: string;
  state: string;
  diagnostics: ProductionDiagnostic[];
}

export interface ProductionStatus {
  production_id: string;
  book_id: string;
  name: string;
  stages: ProductionStageStatus[];
  graph_diagnostics: ProductionDiagnostic[];
  overall_ready: boolean;
  overall_percent: number;
}

export function createProduction(
  bookId: string,
  name?: string,
): Promise<ProductionSummary> {
  return request<ProductionSummary>(
    `/api/production-studio/books/${bookId}/productions`,
    { method: "POST", body: JSON.stringify({ name: name ?? null }) },
  );
}

export function getProductionStatus(productionId: string): Promise<ProductionStatus> {
  return request<ProductionStatus>(
    `/api/production-studio/productions/${productionId}/status`,
  );
}

//: `STAGE_ORDER`, mirrored from `numeria_forge.production.models` --
//: the fixed, deterministic Story -> Artwork -> Voice -> Animation
//: Timeline order every `ProductionStatus.stages` array is already
//: returned in server-side; kept here too so the frontend never has
//: to guess an ordering if it ever needs to render stage names before
//: a status response has arrived.
export const STAGE_ORDER = ["story", "artwork", "voice", "animation"] as const;

export interface ProductionAction {
  id: string;
  label: string;
  reason: string;
}

export interface ProductionPlan {
  production_id: string;
  current_stage: string;
  completion_percent: number;
  recommended_actions: ProductionAction[];
  available_actions: ProductionAction[];
  blocked_actions: ProductionAction[];
  diagnostics: ProductionDiagnostic[];
}

//: v0.86.0 -- "Producer Planning Foundation". Deterministic, read-only
//: -- calculates the valid next actions from the same status board
//: `getProductionStatus` already returns. No AI, no execution.
export function getProductionPlan(productionId: string): Promise<ProductionPlan> {
  return request<ProductionPlan>(
    `/api/production-studio/productions/${productionId}/plan`,
  );
}


//: v5.0.0 ("Production Pipeline") -- Scene-native Story/Artwork/Voice
//: progress for a Book (works for *any* Book shape, unlike
//: `ProductionStatus.stages`, which only resolves for a picture-book
//: Production) plus the Release Ceremony's readiness gates and
//: governed write.

export interface DepartmentSummary {
  name: string;
  ready_count: number;
  total_count: number;
  started: boolean;
  percent: number;
  ready: boolean;
}

export interface SceneProductionStatus {
  scene_id: string;
  book_id: string;
  title: string;
  story: string;
  artwork: string;
  voice: string;
  diagnostics: ProductionDiagnostic[];
  // v8.0.0 -- "Creative Story Studio". True when this Scene's
  // published artwork was generated from an earlier content
  // revision than the Scene carries right now.
  artwork_stale: boolean;
}

export interface BookDepartmentProgress {
  book_id: string;
  scenes: SceneProductionStatus[];
  departments: DepartmentSummary[];
}

export function getBookDepartmentProgress(bookId: string): Promise<BookDepartmentProgress> {
  return request<BookDepartmentProgress>(
    `/api/production-studio/books/${bookId}/department-progress`,
  );
}

export interface ReleaseGate {
  name: string;
  required: boolean;
  passed: boolean;
  reason: string;
}

// v8.0.0 -- "Creative Story Studio". One past release, exactly as
// written into the Production's own `release_history` at the moment
// it was released -- version/timestamp/who/gates, plus a per-Scene
// snapshot (content_revision + which ArtworkTake was published)
// pinning what was actually live. Read-only; Studio never edits it.
export interface ReleaseHistoryEntry {
  version: string;
  released_at: string;
  released_by: string;
  gates: { name: string; required: boolean; passed: boolean }[];
  scenes: {
    scene_id: string;
    title: string;
    content_revision: number;
    published_take_id: string | null;
  }[];
}

export interface ReleaseReadiness {
  production_id: string;
  book_id: string;
  gates: ReleaseGate[];
  ready: boolean;
  // v8.0.0 -- "Creative Story Studio". Every past release on this
  // Production, oldest first. `[]` if never released.
  release_history: ReleaseHistoryEntry[];
}

export function getReleaseReadiness(productionId: string): Promise<ReleaseReadiness> {
  return request<ReleaseReadiness>(
    `/api/production-studio/productions/${productionId}/release-readiness`,
  );
}

//: The Release Ceremony's governed write -- refuses (rejects with the
//: server's error message) if a required gate hasn't passed or
//: `version` repeats a prior release. Returns the readiness snapshot
//: that was used to approve the write.
export function releaseProduction(
  productionId: string,
  version: string,
  releasedBy: string,
): Promise<ReleaseReadiness> {
  return request<ReleaseReadiness>(
    `/api/production-studio/productions/${productionId}/release`,
    {
      method: "POST",
      body: JSON.stringify({ version, released_by: releasedBy }),
    },
  );
}
