import type { CanonDiagnostic } from "./canon-diagnostic";

export interface ConceptDraft {
  name: string;
  summary: string;
  formal_definition: string;
  kid_friendly_definition: string;
  real_world_examples: string[];
  related_concepts: string[];
}

export interface ConceptValidationResult {
  valid: boolean;
  errors: string[];
  warnings: string[];
  proposed_id: string | null;
  proposed_path: string | null;
  diagnostics: CanonDiagnostic[];
}

export interface PublishedConcept {
  id: string;
  name: string;
  path: string;
  message: string;
}

const API_BASE_URL = "http://127.0.0.1:8001";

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

export function validateConcept(
  draft: ConceptDraft,
): Promise<ConceptValidationResult> {
  return postJson<ConceptValidationResult>(
    "/api/creator/concepts/validate",
    draft,
  );
}

export function publishConcept(
  draft: ConceptDraft,
): Promise<PublishedConcept> {
  return postJson<PublishedConcept>(
    "/api/creator/concepts/publish",
    draft,
  );
}
