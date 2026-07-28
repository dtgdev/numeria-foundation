/** Client for `/api/generation-providers` (v0.96.0 -- "Creative
 * Generation Provider Framework"). One read-only endpoint: every
 * known generation domain's resolved default provider, plus every
 * registered provider's capabilities. Mirrors `api/bookStudio.ts`'s
 * fetch-wrapper convention. */

const API_BASE_URL = "http://127.0.0.1:8001";

async function request<TResponse>(path: string): Promise<TResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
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

export interface ProviderCapabilities {
  artwork: boolean;
  voice: boolean;
  animation: boolean;
  video: boolean;
  music: boolean;
  book_rendering: boolean;
  supports_seed: boolean;
  supports_negative_prompt: boolean;
  supports_transparency: boolean;
  max_resolution: [number, number] | null;
  max_duration_seconds: number | null;
}

export interface RegisteredProvider {
  provider_id: string;
  provider_version: string;
  capabilities: ProviderCapabilities;
}

export interface DomainProviderStatus {
  domain: string;
  provider_id: string | null;
  provider_version: string | null;
  configured: boolean;
  status: string;
}

export interface GenerationProvidersResponse {
  domains: DomainProviderStatus[];
  registered_providers: RegisteredProvider[];
}

export function fetchGenerationProviders(): Promise<GenerationProvidersResponse> {
  return request<GenerationProvidersResponse>("/api/generation-providers");
}
