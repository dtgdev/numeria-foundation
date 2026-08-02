export type AiEntityType = "Character" | "Concept" | "Scene" | "Relationship";

export interface AiDraftRequest {
  entity_type: AiEntityType;
  brief: string;
  partial: Record<string, unknown>;
}

export interface AiDraftResponse {
  draft: Record<string, unknown>;
  rationale: string;
  context_entities: string[];
}

export interface AiStatusResponse {
  configured: boolean;
  model: string | null;
  detail: string;
  /** True when the backend actually answered the request (whether or
   * not `configured` is true). False only when the request itself
   * could not complete -- backend not running, network error, etc.
   * Lets the UI tell "no API key set" apart from "can't reach the
   * backend at all," which a single `configured: false` cannot. */
  reachable: boolean;
}

const API_BASE_URL = "http://127.0.0.1:8001";

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`);

  if (!response.ok) {
    throw new Error(
      `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return response.json() as Promise<T>;
}

async function postJson<TResponse extends object>(
  path: string,
  body: unknown,
): Promise<TResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });

  const payload = (await response.json()) as
    | TResponse
    | { detail?: string };

  if (!response.ok) {
    throw new Error(
      "detail" in payload && payload.detail
        ? payload.detail
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as TResponse;
}

export async function getAiStatus(): Promise<AiStatusResponse> {
  try {
    const result = await getJson<Omit<AiStatusResponse, "reachable">>(
      "/api/ai/status",
    );
    return { ...result, reachable: true };
  } catch {
    // The backend never answered -- distinct from a real
    // `configured: false` response, which still reaches here fine.
    return {
      configured: false,
      model: null,
      detail: "Could not reach the AI backend.",
      reachable: false,
    };
  }
}

export function generateAiDraft(
  request: AiDraftRequest,
): Promise<AiDraftResponse> {
  return postJson<AiDraftResponse>("/api/ai/draft", request);
}
