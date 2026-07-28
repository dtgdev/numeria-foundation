/** Client for the Production Job API (v0.87.0 -- "Production Job
 * Foundation"; job fields extended in v0.88.0 -- "Job Processing";
 * attempt result shape extended in v0.89.0 -- "Governed Production
 * Handlers"; `parameters` + eligible-target listing added in v0.92.0
 * -- "Parameterized Production Actions"). Mirrors
 * `api/productionStudio.ts`'s fetch-wrapper convention.
 *
 * A deliberately separate module, not folded into `productionStudio.ts`:
 * the backend itself keeps jobs under a distinct URL namespace
 * (`/api/productions/{id}/jobs`, `/api/production-jobs/{id}`) from
 * status/plan (`/api/production-studio/...`), per
 * `PRODUCTION_JOB_FOUNDATION.md`'s own "jobs are a genuinely different
 * resource than the read-only status board" reasoning -- this client
 * keeps that same boundary.
 *
 * First frontend consumer of this API surface: v0.87-89 built the
 * whole create -> claim -> revalidate -> run -> handler pipeline, but
 * nothing in the Studio ever called it until now.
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

export interface ProductionJobAttempt {
  attempt_id: string;
  attempt_number: number;
  status: string;
  started_at: string;
  finished_at: string | null;
  error_code: string | null;
  error_message: string | null;
  //: v0.88.0 placeholder shape: {placeholder: true, outcome, message}.
  //: v0.89.0 real-handler shape adds placeholder: false plus
  //: changed_entity_ids/created_entity_ids/artifact_paths. Left as a
  //: loosely-typed record -- the same "still evolving per-action"
  //: reasoning the backend's own ProductionJobAttemptResponse.result
  //: docstring gives for not over-specifying this.
  result: {
    placeholder?: boolean;
    outcome?: string;
    message?: string;
    changed_entity_ids?: string[];
    created_entity_ids?: string[];
    artifact_paths?: string[];
  } | null;
}

export interface ProductionJob {
  job_id: string;
  production_id: string;
  action_id: string;
  action_label: string;
  status: string;
  idempotency_key: string | null;
  approved_by: string;
  approved_at: string;
  note: string | null;
  reason: string;
  created_at: string;
  updated_at: string;
  claimed_by: string | null;
  claimed_at: string | null;
  lease_expires_at: string | null;
  attempt_count: number;
  attempts: ProductionJobAttempt[];
  //: v0.92.0 -- null for every classic job; the validated
  //: {parameter_name: entity_id} target mapping for a parameterized
  //: one (artwork.generate/voice.generate).
  parameters: Record<string, string> | null;
}

export function listProductionJobs(productionId: string): Promise<ProductionJob[]> {
  return request<ProductionJob[]>(`/api/productions/${productionId}/jobs`);
}

export function getProductionJob(jobId: string): Promise<ProductionJob> {
  return request<ProductionJob>(`/api/production-jobs/${jobId}`);
}

export interface CreateProductionJobInput {
  actionId: string;
  approvedBy?: string;
  note?: string;
  idempotencyKey?: string;
  //: v0.92.0 -- supply only for a parameterized actionId (e.g.
  //: { artwork_id: "NUM-ARTWORK-000001" } for "artwork.generate").
  //: Validated server-side; omitted/undefined for every classic
  //: actionId, unchanged from v0.87.0.
  parameters?: Record<string, string>;
}

export function createProductionJob(
  productionId: string,
  input: CreateProductionJobInput,
): Promise<ProductionJob> {
  return request<ProductionJob>(`/api/productions/${productionId}/jobs`, {
    method: "POST",
    body: JSON.stringify({
      action_id: input.actionId,
      approved_by: input.approvedBy ?? null,
      note: input.note ?? null,
      idempotency_key: input.idempotencyKey ?? null,
      parameters: input.parameters ?? null,
    }),
  });
}

//: v0.92.0 -- "Parameterized Production Actions". One entity
//: currently eligible to be actionType's target for a Production --
//: what the Planning card's own target picker lists. Field-for-field
//: the backend's ParameterizedActionTargetResponse.
//:
//: v0.93.1 adds status_summary/take_count/last_generated_at -- a
//: target's current take state (Published / Approved, not yet
//: published / N draft takes / No take generated yet), so a producer
//: can see what they're about to regenerate before they queue
//: another take. Field names match the backend's snake_case JSON
//: directly, same convention every other field in this file follows.
export interface ParameterizedActionTarget {
  id: string;
  label: string;
  status_summary: string;
  take_count: number;
  last_generated_at: string | null;
}

export function listParameterizedActionTargets(
  productionId: string,
  actionType: string,
): Promise<ParameterizedActionTarget[]> {
  return request<ParameterizedActionTarget[]>(
    `/api/productions/${productionId}/parameterized-actions/${actionType}/targets`,
  );
}

export function cancelProductionJob(jobId: string): Promise<ProductionJob> {
  return request<ProductionJob>(`/api/production-jobs/${jobId}/cancel`, {
    method: "POST",
  });
}

//: A job hasn't reached a terminal state yet -- mirrors the backend's
//: own ten-state model (`numeria_forge.production.jobs.JobStatus`);
//: only these five are ever reachable by the CLI/backend today (no
//: retry-scheduled emitter exists yet).
const TERMINAL_STATUSES = new Set([
  "succeeded",
  "failed",
  "blocked",
  "superseded",
  "cancelled",
]);

export function isTerminalJobStatus(status: string): boolean {
  return TERMINAL_STATUSES.has(status);
}
