import type { CanonDiagnostic } from "./canon-diagnostic";
import { extractErrorMessage } from "./httpError";

export interface StoryArchitectSceneDraft {
  title: string;
  narrative_purpose: string;
  educational_purpose: string;
  narrative_beat: string;
  emotion: string | null;
  summary: string;
  /** v4.8.1 -- secondary Characters (beyond the Hero) and an
   * optional Location, both real Canon references. */
  characters: string[];
  location_id: string | null;
  location_name: string | null;
  /** v4.11.0 -- "Architect as Primary Workspace". The real manuscript
   * prose, written by the author in the Write stage -- always "" on a
   * freshly-generated scene (the AI never authors it). Distinct from
   * `summary`, which stays a short structural synopsis. */
  draft: string;
}

export interface StoryBlueprintDraftRequest {
  brief: string;
  hero_id?: string | null;
}

export interface StoryBlueprintDraftResponse {
  title: string;
  summary: string;
  learning_goal: string;
  target_age_min: number;
  target_age_max: number;
  hero_id: string;
  hero_name: string;
  primary_concept_id: string;
  primary_concept_name: string;
  scenes: StoryArchitectSceneDraft[];
  rationale: string;
  context_entities: string[];
}

export interface StoryBlueprintSceneInput {
  title: string;
  narrative_purpose: string;
  educational_purpose: string;
  narrative_beat: string;
  emotion?: string | null;
  summary: string;
  /** v4.11.0 -- the Write stage's manuscript text (up to 20,000
   * chars server-side, matching `LivingStoryCanvas`'s own manuscript
   * field cap -- see app/models/story_architect.py). */
  draft?: string;
  participants: string[];
  concepts: string[];
  /** v4.8.1 -- optional real Location reference. */
  location_id?: string | null;
}

export interface StoryBlueprintPublishRequest {
  title: string;
  summary: string;
  learning_goal: string;
  grade_band: string;
  target_age_min: number;
  target_age_max: number;
  hero_id: string;
  primary_concept_id: string;
  scenes: StoryBlueprintSceneInput[];
}

export interface StoryBlueprintPublishResult {
  book_id: string;
  book_path: string;
  learning_objective_id: string;
  learning_objective_path: string;
  scene_ids: string[];
  relationship_ids: string[];
  message: string;
}

export interface StoryBlueprintValidationResult {
  valid: boolean;
  errors: string[];
  diagnostics: CanonDiagnostic[];
}

/** v4.13.0 -- "Blueprint Alignment". A snapshot of the book-level
 * story vision at a point in time -- either what the scenes were
 * last aligned to, or what it is right now. */
export interface StoryAlignmentVision {
  title: string;
  summary: string;
  learning_goal: string;
  target_age_min: number;
  target_age_max: number;
  hero_name: string;
  concept_name: string;
}

export interface StoryAlignmentSceneInput {
  index: number;
  title: string;
  narrative_purpose: string;
  educational_purpose: string;
  narrative_beat: string;
  emotion?: string | null;
  summary: string;
}

export type AlignmentMode = "preserve" | "adapt";

export interface StoryAlignmentRequest {
  previous_vision: StoryAlignmentVision;
  current_vision: StoryAlignmentVision;
  alignment_mode: AlignmentMode;
  custom_instruction?: string | null;
  scenes: StoryAlignmentSceneInput[];
}

export type SceneAlignmentStatus =
  | "aligned"
  | "needs_refinement"
  | "strongly_supported";

export interface StoryAlignmentSceneResult {
  index: number;
  status: SceneAlignmentStatus;
  reasoning: string;
  revised_narrative_purpose: string;
  revised_educational_purpose: string;
  revised_summary: string;
}

export interface StoryAlignmentResponse {
  scenes: StoryAlignmentSceneResult[];
  overall_note: string;
}

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://localhost:8001";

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

  const payload = (await response.json()) as TResponse | { detail?: string };

  if (!response.ok) {
    throw new Error(extractErrorMessage(payload, response));
  }

  return payload as TResponse;
}

export function generateStoryBlueprint(
  request: StoryBlueprintDraftRequest,
): Promise<StoryBlueprintDraftResponse> {
  return postJson<StoryBlueprintDraftResponse>(
    "/api/story-architect/blueprint",
    request,
  );
}

export function validateStoryBlueprint(
  request: StoryBlueprintPublishRequest,
): Promise<StoryBlueprintValidationResult> {
  return postJson<StoryBlueprintValidationResult>(
    "/api/story-architect/validate",
    request,
  );
}

export function publishStoryBlueprint(
  request: StoryBlueprintPublishRequest,
): Promise<StoryBlueprintPublishResult> {
  return postJson<StoryBlueprintPublishResult>(
    "/api/story-architect/publish",
    request,
  );
}

export function alignStoryBlueprint(
  request: StoryAlignmentRequest,
): Promise<StoryAlignmentResponse> {
  return postJson<StoryAlignmentResponse>(
    "/api/story-architect/align",
    request,
  );
}
