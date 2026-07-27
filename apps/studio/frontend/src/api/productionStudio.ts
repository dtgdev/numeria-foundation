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
    | { detail?: string | { message?: string } };

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? payload.detail
        : undefined;
    const message =
      detail && typeof detail === "object" ? detail.message : detail;
    throw new Error(
      typeof message === "string"
        ? message
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as TResponse;
}

export interface ProductionSummary {
  id: string;
  name: string;
  book_id: string;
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
