/** Client for `/api/galaxies` (Task 2 -- "Galaxy Canon System").
 * Mirrors `api/dashboard.ts`'s fetch-wrapper convention.
 *
 * One endpoint consumed by the frontend today: the summary list,
 * whose `exploration_state` (`"active" | "emerging" | "unexplored"`)
 * is what `CharacterUniverse.tsx` uses to render "Awaiting Discovery"
 * for Unexplored galaxies instead of the static hover subtitle every
 * other galaxy gets -- the concrete, honest instance of "existing
 * visual rendering consumes Canon data" the PRD's acceptance criteria
 * ask for. `galaxy_id`/`slug`/`status`/`version` are exposed too
 * (unused by the Cosmos view today) so a future Galaxy governance
 * panel can reuse this same client without a second one.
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

export type GalaxyExplorationState = "active" | "emerging" | "unexplored";

export interface GalaxySummary {
  galaxy_id: string;
  slug: string;
  name: string;
  display_name: string;
  status: string;
  exploration_state: GalaxyExplorationState;
  version: string;
}

//: Read-only. Every registered Galaxy Canon record, regardless of
//: status -- the Cosmos view only cares about `exploration_state`
//: per `slug` (== `UniverseGalaxyKey`, see universeProfile.ts).
export function listGalaxies(): Promise<GalaxySummary[]> {
  return request<GalaxySummary[]>("/api/galaxies");
}
