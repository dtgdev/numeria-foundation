/** Client for `/api/dashboard` (v1.10.0 -- "Universe Dashboard
 * Experience Redesign"). Mirrors `api/productionStudio.ts`'s
 * fetch-wrapper convention.
 *
 * One endpoint: a live, read-only Universe Health sweep. Everything
 * else the redesigned dashboard needs (Production Journey, Current
 * Productions, Recommended Next Actions) is already served by
 * `api/productionStudio.ts` plus the client-side entity graph -- see
 * `studios/DashboardStudio/dashboardProfile.ts`.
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

export interface DashboardDiagnostic {
  severity: string;
  code: string;
  message: string;
  location: string | null;
  entity_type: string | null;
  entity_id: string | null;
}

export interface DashboardFindingGroup {
  label: string;
  entity_type: string | null;
  count: number;
  critical_count: number;
  warning_count: number;
  info_count: number;
  sample_messages: string[];
}

export interface DashboardDimensionScore {
  dimension: string;
  critical_count: number;
  warning_count: number;
  info_count: number;
}

export interface DashboardHealth {
  score: number;
  critical_count: number;
  warning_count: number;
  suggestion_count: number;
  dimensions: DashboardDimensionScore[];
  groups: DashboardFindingGroup[];
  diagnostics: DashboardDiagnostic[];
}

//: Read-only -- generates nothing, changes no validator's behavior.
//: Lazy-load this after the dashboard's initial render (spec section
//: 17, "Performance Requirements"): it re-runs the full validator
//: registry against the live Canon, so it isn't as cheap as reading
//: already-loaded `entities`.
export function getUniverseHealth(): Promise<DashboardHealth> {
  return request<DashboardHealth>("/api/dashboard/health");
}
