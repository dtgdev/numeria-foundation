import type { CanonDiagnostic } from "./canon-diagnostic";

export interface SceneDraft {
  name: string;
  summary: string;
  book?: string;
  participants: string[];
  concepts: string[];
}

export interface SceneValidationResult {
  valid: boolean;
  errors: string[];
  warnings: string[];
  proposed_id: string | null;
  proposed_path: string | null;
  diagnostics: CanonDiagnostic[];
}

export interface PublishedScene {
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

export function validateScene(
  draft: SceneDraft,
): Promise<SceneValidationResult> {
  return postJson<SceneValidationResult>(
    "/api/creator/scenes/validate",
    draft,
  );
}

export function publishScene(
  draft: SceneDraft,
): Promise<PublishedScene> {
  return postJson<PublishedScene>(
    "/api/creator/scenes/publish",
    draft,
  );
}
