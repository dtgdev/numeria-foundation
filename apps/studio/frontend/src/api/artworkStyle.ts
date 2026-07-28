/** Client for `/api/artwork-style` (v1.1.0 -- "Artwork Style Bible
 * Foundation"). Mirrors `api/artwork-authoring.ts`'s fetch-wrapper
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

export interface ColorPalette {
  primary: string[];
}

export interface TargetAge {
  min: number | null;
  max: number | null;
}

export interface StyleBibleGovernedFields {
  name: string;
  style_family: string;
  color_palette: ColorPalette;
  line_style: string;
  lighting: string;
  rendering: string;
  camera: string;
  humor: string | null;
  target_age: TargetAge | null;
  description: string | null;
}

export interface StyleBibleSummary {
  id: string;
  name: string;
  status: string;
  style_family: string | null;
  is_default: boolean;
}

export interface ResolvedStyle {
  style_bible_id: string;
  name: string;
  style_family: string;
  color_palette_primary: string[];
  line_style: string;
  lighting: string;
  rendering: string;
  camera: string;
  humor: string | null;
  target_age_min: number | null;
  target_age_max: number | null;
  version: string;
}

export interface StyleBibleUsageItem {
  take_id: string;
  label: string;
  approval_status: string;
  published: boolean;
}

export interface StyleBibleDetail {
  id: string;
  status: string;
  is_default: boolean;
  fields: StyleBibleGovernedFields;
  resolved: ResolvedStyle | null;
  resolution_error: string | null;
  validation_warnings: string[];
  usage: StyleBibleUsageItem[];
}

export function listStyleBibles(): Promise<StyleBibleSummary[]> {
  return request<StyleBibleSummary[]>("/api/artwork-style/style-bibles");
}

export function getStyleBible(styleBibleId: string): Promise<StyleBibleDetail> {
  return request<StyleBibleDetail>(
    `/api/artwork-style/style-bibles/${styleBibleId}`,
  );
}

export function createStyleBible(
  fields: StyleBibleGovernedFields,
): Promise<StyleBibleDetail> {
  return postJson<StyleBibleDetail>("/api/artwork-style/style-bibles", { fields });
}

export function updateStyleBible(
  styleBibleId: string,
  fields: StyleBibleGovernedFields,
): Promise<StyleBibleDetail> {
  return patchJson<StyleBibleDetail>(
    `/api/artwork-style/style-bibles/${styleBibleId}`,
    { fields },
  );
}

export function publishStyleBible(styleBibleId: string): Promise<StyleBibleDetail> {
  return postJson<StyleBibleDetail>(
    `/api/artwork-style/style-bibles/${styleBibleId}/publish`,
  );
}
