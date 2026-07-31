/** Client for `/api/asset-management` (v0.98.0 -- "Production Asset
 * Management Studio"). Every function here is a `GET` -- read-only.
 * Mutating actions (approve/reject/publish/regenerate) are NOT
 * defined in this file; `AssetManagementStudio` imports
 * `approveArtworkTake`/`rejectArtworkTake`/`publishArtworkTake`/
 * `generateArtwork` straight from `api/artwork-authoring.ts` (v0.65.0/
 * v0.67.0) instead, so this Studio can never drift from what the
 * existing Authoring panel already calls for the same actions. */

const API_BASE_URL = "http://127.0.0.1:8001";

async function get<TResponse>(path: string): Promise<TResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
  });

  const payload = (await response.json()) as TResponse | { detail?: string };

  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload && payload.detail
        ? String(payload.detail)
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as TResponse;
}

export interface AssetSummary {
  id: string;
  name: string;
  artwork_id: string | null;
  status: "published" | "approved" | "rejected" | "draft" | string;
  approval_status: string;
  published: boolean;
  provider_id: string | null;
  provider_version: string | null;
  model: string | null;
  requested_at: string | null;
  image: {
    path?: string;
    format?: string;
    width?: number;
    height?: number;
    file_size_bytes?: number;
  };
  validation: {
    passed?: boolean;
    format_ok?: boolean;
    dimensions_ok?: boolean;
    file_integrity_ok?: boolean;
    reasons?: string[];
  };
  //: The take's own `quality:` block (v1.4.0 -- "Artwork Quality Gate
  //: Foundation"), read straight from Canon. `{}` when no Quality
  //: Profile has evaluated this take yet.
  quality: {
    //: v1.14.3 adds `"ERROR"` -- see `error` below. Distinct from
    //: `"FAIL"`: `"ERROR"` means the evaluator couldn't run at all.
    status?: "PASS" | "WARNING" | "FAIL" | "ERROR" | string;
    quality_profile_id?: string;
    evaluated_at?: string;
    checks?: {
      code: string;
      label: string;
      passed: boolean;
      blocking: boolean;
      //: v1.14.3 -- "blocking" or "advisory".
      severity?: "blocking" | "advisory" | string;
      message: string;
    }[];
    //: v1.14.3. Present only when `status === "ERROR"`.
    error?: { code: string; message: string } | null;
    //: v1.14.3. A producer's manual sign-off, recorded alongside
    //: (never instead of) the automated status.
    manual_review?: {
      review_type: string;
      reviewed_by: string;
      reason: string;
      timestamp: string;
    };
  };
  //: v1.6.7 -- "Asset Kind Badge". `"character"` when this take
  //: fulfills an `Artwork` slot, `"scene"` when it fulfills a
  //: `SceneArtwork` slot (v1.6.6 -- "Scene Illustration Generation").
  //: `null` only for a dangling/unresolvable `artwork_id`.
  artwork_kind: "character" | "scene" | null;
  character_id: string | null;
  character_name: string | null;
  //: v1.6.7 -- populated instead of `character_id`/`character_name`
  //: when `artwork_kind === "scene"`.
  scene_id: string | null;
  scene_name: string | null;
  book_id: string | null;
  production_id: string | null;
}

export interface AssetDetail extends AssetSummary {
  generation: Record<string, unknown>;
  notes: string;
}

export interface ArtworkVersionHistory {
  artwork_id: string;
  published_take_id: string | null;
  takes: AssetSummary[];
}

export interface AssetCompareResponse {
  take_a: AssetDetail;
  take_b: AssetDetail;
}

export interface MissingAssetGroup {
  kind: string;
  label: string;
  total_targets: number;
  missing_count: number;
  missing_items: { id: string; label: string }[];
}

export interface ProductionDashboardResponse {
  production_id: string;
  name: string;
  overall_percent: number;
  overall_ready: boolean;
  total_assets: number;
  published_assets: number;
  pending_assets: number;
  rejected_assets: number;
  missing: MissingAssetGroup[];
}

export interface ProductionAssetsResponse {
  production_id: string;
  assets: Record<string, unknown>[];
}

export interface AssetTakeFilters {
  status?: string;
  provider_id?: string;
  model?: string;
  //: v1.6.7 -- "character" | "scene".
  artwork_kind?: string;
  character_id?: string;
  book_id?: string;
  production_id?: string;
}

export function fetchArtworkTakes(filters: AssetTakeFilters = {}): Promise<AssetSummary[]> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value);
  }
  const query = params.toString();
  return get<AssetSummary[]>(
    `/api/asset-management/artwork-takes${query ? `?${query}` : ""}`,
  );
}

export function fetchArtworkTake(takeId: string): Promise<AssetDetail> {
  return get<AssetDetail>(`/api/asset-management/artwork-takes/${takeId}`);
}

export function fetchArtworkHistory(artworkId: string): Promise<ArtworkVersionHistory> {
  return get<ArtworkVersionHistory>(`/api/asset-management/artwork/${artworkId}/history`);
}

export function compareArtworkTakes(
  takeA: string,
  takeB: string,
): Promise<AssetCompareResponse> {
  const params = new URLSearchParams({ take_a: takeA, take_b: takeB });
  return get<AssetCompareResponse>(`/api/asset-management/compare?${params.toString()}`);
}

export function fetchProductionAssets(productionId: string): Promise<ProductionAssetsResponse> {
  return get<ProductionAssetsResponse>(`/api/asset-management/production/${productionId}/assets`);
}

export function fetchProductionDashboard(
  productionId: string,
): Promise<ProductionDashboardResponse> {
  return get<ProductionDashboardResponse>(
    `/api/asset-management/production/${productionId}/dashboard`,
  );
}
