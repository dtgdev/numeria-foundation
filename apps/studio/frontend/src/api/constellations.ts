/** Client for `/api/constellations` (Task 3 -- "Constellation
 * Framework"). Mirrors `api/dashboard.ts`/`api/galaxies.ts`'s
 * fetch-wrapper convention.
 *
 * NOTE on naming: this is a *different* concept from
 * `UniverseConstellationEdge` in `universeProfile.ts` (a hero's web
 * of relationship bonds, "reveal a hero's constellation"). This
 * module's `ConstellationSummary` is the Task 3 sense of the word --
 * a named grouping of mathematical ideas within a Galaxy (e.g.
 * Calculus Galaxy's "Optimization Constellation"). The two never
 * share a type, a component, or a CSS class; see
 * docs/architecture/CONSTELLATION_FRAMEWORK.md for the full
 * three-way disambiguation.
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

export interface ConstellationSummary {
  constellation_id: string;
  slug: string;
  galaxy: string;
  name: string;
  display_name: string;
  status: string;
  version: string;
  //: v3.3.0 -- "Task 4: Cosmos Expansion and Navigation". The
  //: Constellation's own point in the sky, so the in-Cosmos search
  //: box can travel Universe -> Galaxy -> Constellation -> Hero.
  camera_anchor_x: number;
  camera_anchor_y: number;
}

//: Read-only. Every registered Constellation Canon record, regardless
//: of status -- optionally filtered to one Galaxy's `slug` (the
//: live, authoritative "which constellations does this galaxy have"
//: answer; never trust a stored list on the Galaxy record itself).
export function listConstellations(
  galaxySlug?: string,
): Promise<ConstellationSummary[]> {
  const query = galaxySlug ? `?galaxy=${encodeURIComponent(galaxySlug)}` : "";
  return request<ConstellationSummary[]>(`/api/constellations${query}`);
}
