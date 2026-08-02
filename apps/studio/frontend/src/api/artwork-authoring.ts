/** Client for `/api/artwork-authoring` (v0.65.0 -- "Canon Authoring
 * Studio"; extended in v0.67.0 -- "Artwork Generation Pipeline").
 * Mirrors `api/voice-authoring.ts`'s fetch-wrapper convention;
 * `attachAsset` is the one endpoint that sends `multipart/form-data`
 * instead of JSON, so it bypasses the shared `request` helper's JSON
 * content-type header.
 *
 * v0.67.0 adds the ArtworkTake generate/approve/reject/publish
 * client functions, mirroring `api/voice-authoring.ts`'s own take
 * functions field-for-field. */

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

export const ARTWORK_CATEGORIES = [
  "turnaround",
  "expression",
  "pose",
  "palette",
  "costume",
  "prop",
  // v3.7.0 -- "Hero Signature Portrait System". The one canonical,
  // definitive portrait -- mirrors the backend's own
  // `ARTWORK_CATEGORIES` addition field-for-field.
  "signature_portrait",
] as const;

export type ArtworkCategory = (typeof ARTWORK_CATEGORIES)[number];

export interface CreateArtworkRequest {
  character_id: string;
  category: string;
  name?: string | null;
  source_prompt?: string;
  notes?: string;
  supersedes?: string | null;
}

export interface UpdateArtworkRequest {
  //: v1.28.0 -- "Artwork Take Studio", Draft Workflow Rename action.
  name?: string;
  category?: string;
  source_prompt?: string;
  generation_metadata?: Record<string, unknown>;
  notes?: string;
}

export interface PublishedArtwork {
  id: string;
  name: string;
  path: string;
  message: string;
}

/** One check's outcome within a `QualityReport` (v1.4.0 -- "Artwork
 * Quality Gate Foundation", `severity` added v1.14.3 -- "Artwork
 * Quality Evaluation Transparency"). Mirrors `numeria_forge.quality.
 * evaluator.QualityCheck.to_dict()` field-for-field. */
export interface QualityCheck {
  code: string;
  label: string;
  passed: boolean;
  blocking: boolean;
  //: v1.14.3. `"blocking"` (fails the take) or `"advisory"` (never
  //: does) -- a display-ready read of `blocking`, see `QualityCheck.
  //: severity` in evaluator.py.
  severity: "blocking" | "advisory" | string;
  message: string;
}

/** v1.14.3 -- "Artwork Quality Evaluation Transparency". Present only
 * when `QualityReport.status === "ERROR"`: the evaluator itself could
 * not produce a verdict (it crashed, or the Quality Profile it needed
 * failed to resolve) -- distinct from `"FAIL"`, which means the
 * evaluator ran fine and the image simply did not pass. */
export interface QualityEvaluationError {
  code: string;
  message: string;
}

/** v1.14.3. A producer's manual sign-off on a take, recorded
 * alongside (never instead of) whatever the automated `status` says.
 * Mirrors `record_manual_quality_review()`'s own written shape. */
export interface QualityManualReview {
  review_type: "manual" | string;
  reviewed_by: string;
  reason: string;
  timestamp: string;
}

/** A take's own recorded `quality:` block -- an immutable snapshot of
 * one evaluation against one `ArtworkQualityProfile`. Mirrors
 * `numeria_forge.quality.evaluator.QualityReport.to_dict()`
 * field-for-field. Empty object (`{}`) means the take has never been
 * evaluated. */
export interface QualityReport {
  take_id: string;
  quality_profile_id: string;
  quality_profile_version: string;
  evaluator_version: string;
  evaluated_at: string;
  //: v1.14.3 adds `"ERROR"` -- see `QualityEvaluationError` above.
  //: Never confuse it with `"FAIL"`: `"ERROR"` means Numeria could not
  //: judge the image, `"FAIL"` means it did and the image did not
  //: pass.
  status: "PASS" | "WARNING" | "FAIL" | "ERROR" | string;
  checks: QualityCheck[];
  //: v1.14.3. `null` for every status except `"ERROR"`.
  error: QualityEvaluationError | null;
  //: v1.14.3. Present once a producer has recorded a manual review
  //: (see `requestManualQualityReview()` below); absent otherwise.
  manual_review?: QualityManualReview;
}

export interface ArtworkTakeSummary {
  id: string;
  name: string;
  approval_status: string;
  published: boolean;
  image: {
    path?: string;
    format?: string;
    width?: number;
    height?: number;
    file_size_bytes?: number;
    //: v1.6.4 -- "First Real Image". Unconditional since v1.4.0's own
    //: "cheap, always computable audit provenance" convention -- typed
    //: optional here only because a take generated before that release
    //: predates it.
    checksum?: string;
  };
  validation: {
    passed?: boolean;
    format_ok?: boolean;
    dimensions_ok?: boolean;
    file_integrity_ok?: boolean;
    reasons?: string[];
  };
  //: The take's own `quality:` block (v1.4.0). `{}` (no `status` key)
  //: when no Quality Profile has evaluated this take yet -- the
  //: Studio renders "Not evaluated" rather than fabricating a status.
  quality: Partial<QualityReport>;
  //: The take's own `identity_evaluation:` block (v1.16.0 --
  //: "Character Identity Consistency for Production"). `{}` (no
  //: `status` key) when no Character Identity Continuity evaluation
  //: has run for this take yet. Always its own, separate field --
  //: never merged into `quality` -- per the release's own "One
  //: result must never overwrite or hide the other" rule.
  identity_evaluation: Partial<IdentityReport>;
  generation: Record<string, unknown>;
  notes: string;
}

export interface ArtworkDetail {
  id: string;
  name: string;
  character_id: string | null;
  category: string;
  approval_status: string;
  portrait_slot: boolean;
  source_prompt: string;
  generation_metadata: Record<string, unknown>;
  supersedes: string | null;
  image_path: string;
  notes: string;
  takes: ArtworkTakeSummary[];
  published_take_id: string | null;
}

export interface GenerateArtworkResponse {
  take_id: string;
  image_path: string;
  width: number;
  height: number;
  validation_passed: boolean;
  validation_reasons: string[];
}

export interface ArtworkTakeActionResponse {
  id: string;
  approval_status: string;
  published: boolean;
  message: string;
  //: v1.6.6 -- "Scene Illustration Generation". Non-empty only when
  //: publishing this take triggered an automatic Book recompile --
  //: i.e. this take fulfills a SceneArtwork slot that at least one
  //: Book's own page composes. Always `[]` for a Character Artwork
  //: publish.
  recompiled_book_ids: string[];
  //: v1.9.1 -- "Published Scene Artwork Propagation Fix". `"scene"`
  //: for a SceneArtwork slot, `"character"` for a Character Artwork
  //: slot, `null` if the take's own `artwork` pointer didn't resolve.
  parent_kind: "scene" | "character" | null;
  parent_id: string | null;
  //: Every Book id that depends on this take's Scene, whether or not
  //: its recompile actually succeeded -- a superset of
  //: `recompiled_book_ids`. `[]` for a Character Artwork publish.
  affected_books: string[];
  //: `true` only when `affected_books` is non-empty and every one of
  //: them recompiled successfully.
  books_refreshed: boolean;
}

export interface ArtworkActionResponse {
  id: string;
  approval_status: string;
  portrait_slot: boolean;
  message: string;
}

export interface AttachAssetResponse {
  id: string;
  image_path: string;
  message: string;
}

export function createArtwork(
  request: CreateArtworkRequest,
): Promise<PublishedArtwork> {
  return postJson<PublishedArtwork>("/api/artwork-authoring/artwork", request);
}

export function getArtwork(artworkId: string): Promise<ArtworkDetail> {
  return request<ArtworkDetail>(`/api/artwork-authoring/artwork/${artworkId}`, {
    method: "GET",
  });
}

export function updateArtwork(
  artworkId: string,
  update: UpdateArtworkRequest,
): Promise<ArtworkDetail> {
  return patchJson<ArtworkDetail>(
    `/api/artwork-authoring/artwork/${artworkId}`,
    update,
  );
}

export async function attachAsset(
  artworkId: string,
  file: File,
): Promise<AttachAssetResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(
    `${API_BASE_URL}/api/artwork-authoring/artwork/${artworkId}/asset`,
    { method: "POST", body: formData },
  );

  const payload = (await response.json()) as
    | AttachAssetResponse
    | { detail?: string };

  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload && payload.detail
        ? String(payload.detail)
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as AttachAssetResponse;
}

/** v1.28.0 -- "Artwork Take Studio", Upload Artwork. Mirrors
 * `GenerateForTargetResponse` field-for-field (same take-creation
 * shape, different image source) -- the backend model's own docstring
 * explains why: it lets the Studio render "after Generate" and "after
 * Upload" through one code path. */
export interface UploadTakeResponse {
  take_id: string;
  image_path: string;
  width: number;
  height: number;
  validation_passed: boolean;
  validation_reasons: string[];
}

/** v1.28.0 -- "Artwork Take Studio", Upload Artwork. The take-level
 * sibling of `attachAsset` above -- that call writes straight to the
 * Artwork record's `image_path`, live immediately; this one creates a
 * real Draft `ArtworkTake` that has to earn Approve and Publish like
 * a generated take does. Deliberately mirrors `attachAsset`'s own
 * FormData/fetch shape rather than reusing `postJson`, since this is
 * the other `multipart/form-data` endpoint in this file. */
export async function uploadArtworkTake(
  artworkId: string,
  file: File,
): Promise<UploadTakeResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(
    `${API_BASE_URL}/api/artwork-authoring/artwork/${artworkId}/takes/upload`,
    { method: "POST", body: formData },
  );

  const payload = (await response.json()) as
    | UploadTakeResponse
    | { detail?: string };

  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload && payload.detail
        ? String(payload.detail)
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as UploadTakeResponse;
}

export function approveArtwork(
  artworkId: string,
): Promise<ArtworkActionResponse> {
  return postJson<ArtworkActionResponse>(
    `/api/artwork-authoring/artwork/${artworkId}/approve`,
  );
}

export function rejectArtwork(
  artworkId: string,
  reason = "",
): Promise<ArtworkActionResponse> {
  return postJson<ArtworkActionResponse>(
    `/api/artwork-authoring/artwork/${artworkId}/reject`,
    { reason },
  );
}

export function setPortraitSlot(
  artworkId: string,
  enabled: boolean,
): Promise<ArtworkActionResponse> {
  return postJson<ArtworkActionResponse>(
    `/api/artwork-authoring/artwork/${artworkId}/portrait-slot`,
    { enabled },
  );
}

export function generateArtwork(
  artworkId: string,
): Promise<GenerateArtworkResponse> {
  return postJson<GenerateArtworkResponse>(
    `/api/artwork-authoring/artwork/${artworkId}/generate`,
  );
}

export function approveArtworkTake(
  takeId: string,
): Promise<ArtworkTakeActionResponse> {
  return postJson<ArtworkTakeActionResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/approve`,
  );
}

export function rejectArtworkTake(
  takeId: string,
  reason = "",
): Promise<ArtworkTakeActionResponse> {
  return postJson<ArtworkTakeActionResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/reject`,
    { reason },
  );
}

export function publishArtworkTake(
  takeId: string,
): Promise<ArtworkTakeActionResponse> {
  return postJson<ArtworkTakeActionResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/publish`,
  );
}

export interface QualityReportResponse {
  take_id: string;
  report: QualityReport;
}

/** Re-run the quality gate for one ArtworkTake, writing a fresh
 * `quality:` block (v1.4.0 -- "Artwork Quality Gate Foundation").
 * `qualityProfileId` omitted -> the Foundation's one unambiguous
 * default Quality Profile. Mirrors `forge artwork quality evaluate`'s
 * own resolution rules server-side. */
export function evaluateArtworkTakeQuality(
  takeId: string,
  qualityProfileId?: string | null,
): Promise<QualityReportResponse> {
  return postJson<QualityReportResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/evaluate-quality`,
    { quality_profile_id: qualityProfileId ?? null },
  );
}

/** v1.14.3 -- "Artwork Quality Evaluation Transparency". Records a
 * governed manual review -- most useful exactly when `quality.status
 * === "ERROR"` (the automated evaluator couldn't run) or no Quality
 * Profile ever resolved: a producer looked at the image and made a
 * call, and that call is now on record next to (never instead of)
 * whatever the automated report says. */
export interface ManualQualityReviewResponse {
  take_id: string;
  manual_review: QualityManualReview;
}

export function requestManualQualityReview(
  takeId: string,
  reason: string,
): Promise<ManualQualityReviewResponse> {
  return postJson<ManualQualityReviewResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/quality-manual-review`,
    { reason },
  );
}

// --------------------------------------------------------------------
// v1.16.0 -- "Character Identity Consistency for Production". The
// identity-evaluation sibling of the quality types/functions just
// above -- a separate, parallel evaluation system, never merged into
// `quality`/`QualityReport`. Mirrors `numeria_forge.continuity.model.
// CharacterIdentityResult.to_dict()` / `ContinuityReport.to_dict()`
// field-for-field.

/** One locked trait that differs between a candidate take's own
 * CharacterAppearance and the identity reference currently governing
 * that Character. Mirrors `continuity.model.DriftEntry.to_dict()`. */
export interface IdentityDriftEntry {
  trait: string;
  severity: "warning" | "blocking" | string;
  message: string;
  reference_value: string;
  candidate_value: string;
}

/** One Character's own identity-continuity result within a take's
 * `IdentityReport`. `effective_status` is the field Studio display
 * should read -- `"overridden"` once a producer has recorded a
 * manual override for this Character on this take, otherwise the
 * same as `status`. `status` itself never changes once an override
 * is recorded -- "the automated score must remain unchanged." */
export interface IdentityCharacterResult {
  character_id: string;
  character_name: string;
  status:
    | "passed"
    | "needs_review"
    | "failed"
    | "evaluation_error"
    | "skipped"
    | string;
  effective_status:
    | "passed"
    | "needs_review"
    | "failed"
    | "evaluation_error"
    | "skipped"
    | "overridden"
    | string;
  reference_source: string | null;
  reference_set_id: string | null;
  reference_appearance_id: string | null;
  reference_version: string | null;
  candidate_appearance_id: string | null;
  score: number | null;
  drift: IdentityDriftEntry[];
  reason: string;
  //: Present only once `requestManualIdentityOverride()` has been
  //: called for this Character on this take.
  override: {
    review_type: string;
    reviewed_by: string;
    reason: string;
    automated_score: number | null;
    timestamp: string;
    continuity_profile_version: string | null;
  } | null;
}

/** A take's own recorded `identity_evaluation:` block -- an immutable
 * snapshot of one Character Identity Continuity evaluation against
 * one `CharacterContinuityProfile`. Mirrors `continuity.model.
 * ContinuityReport.to_dict()` field-for-field. Empty object (`{}`)
 * means the take has never been evaluated. */
export interface IdentityReport {
  continuity_profile_id: string | null;
  continuity_profile_version: string | null;
  evaluator_id: string;
  evaluator_version: string;
  evaluated_at: string;
  status:
    | "passed"
    | "needs_review"
    | "failed"
    | "evaluation_error"
    | "skipped"
    | string;
  characters: IdentityCharacterResult[];
  error: { code: string; message: string } | null;
}

export interface IdentityReportResponse {
  take_id: string;
  report: IdentityReport;
}

/** Re-run Character Identity Continuity evaluation for one take,
 * writing a fresh `identity_evaluation:` block (v1.16.0). Mirrors
 * `evaluateArtworkTakeQuality()`'s own resolution rules -- a
 * `continuityProfileId` of `null`/omitted resolves the Foundation's
 * one unambiguous default Continuity Profile. */
export function evaluateArtworkTakeIdentity(
  takeId: string,
  continuityProfileId?: string | null,
): Promise<IdentityReportResponse> {
  return postJson<IdentityReportResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/evaluate-identity`,
    { continuity_profile_id: continuityProfileId ?? null },
  );
}

/** v1.16.0's own governed manual-override fallback -- a producer
 * submits an override with a reason for one Character's identity
 * continuity result within a take. Never rewrites that Character's
 * own automated `status`/`score`/`drift`; only adds an `override:`
 * sub-block. Mirrors `requestManualQualityReview()`'s own shape,
 * extended with `characterId` since one take can involve more than
 * one Character. */
export interface ManualIdentityOverrideResponse {
  take_id: string;
  character_id: string;
  override: {
    review_type: string;
    reviewed_by: string;
    reason: string;
    automated_score: number | null;
    timestamp: string;
    continuity_profile_version: string | null;
  };
}

export function requestManualIdentityOverride(
  takeId: string,
  characterId: string,
  reason: string,
): Promise<ManualIdentityOverrideResponse> {
  return postJson<ManualIdentityOverrideResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/identity-manual-override`,
    { character_id: characterId, reason },
  );
}

/** v1.16.0's own "Regenerate with Identity Lock" action -- distinct
 * from the plain Generate/Regenerate buttons: a new ArtworkTake for
 * the same slot `takeId` belongs to, reusing its own creative brief
 * but re-resolving each participating Character's *current* governing
 * identity reference, linked back to `takeId` as regeneration
 * provenance. The prior take is never modified or deleted -- it stays
 * in history. Mirrors `GenerateArtworkResponse`'s own shape, extended
 * with `regenerated_from_take_id`. */
export interface RegenerateWithIdentityLockResponse {
  take_id: string;
  regenerated_from_take_id: string;
  image_path: string;
  width: number;
  height: number;
  validation_passed: boolean;
  validation_reasons: string[];
}

export function regenerateWithIdentityLock(
  takeId: string,
): Promise<RegenerateWithIdentityLockResponse> {
  return postJson<RegenerateWithIdentityLockResponse>(
    `/api/artwork-authoring/artwork-takes/${takeId}/regenerate-with-identity-lock`,
  );
}

// --------------------------------------------------------------------
// v1.6.1 -- "Artwork Generation Experience". The Target -> Resolved
// Canon -> Provider -> Generate flow: `getCreativeBrief` resolves and
// shows the same five governed inputs `generateForTarget` is about to
// use, before anything is generated; `generateForTarget` is the
// single "Generate Artwork" action -- no Artwork id, no prompt, no
// required provider choice.

export interface ResolvedBibleStatus {
  resolved: boolean;
  id: string | null;
  name: string | null;
  version: string | null;
  //  v1.8.0 -- "Character Appearance Approval & Publishing Workflow"
  //  (Diagnostics section). Populated only on the Appearance row,
  //  only when unresolved because a Draft exists but hasn't been
  //  approved yet.
  draft_id?: string | null;
  draft_name?: string | null;
}

// v1.6.3 -- "Real Provider Readiness". `ready` is no longer always
// `true`: a provider can appear here unready (for diagnostics -- see
// `provider_kind`/`diagnostics` below) but must never be selectable
// for generation in that state (the Studio, not the backend, is
// responsible for disabling it in the picker). `provider_version` is
// `null` only for the one edge case where an explicit `numeria.yaml`
// preference names a provider id that isn't registered at all.
export interface GenerationDiagnostic {
  code: string;
  severity: string;
  message: string;
  provider_id: string;
}

export interface ArtworkProviderOption {
  provider_id: string;
  provider_version: string | null;
  display_name: string;
  ready: boolean;
  provider_kind: string;
  is_default: boolean;
  supports_reference_images: boolean;
  diagnostics: GenerationDiagnostic[];
}

// v1.6.2 -- "Artwork Generation Experience Polish". A read-only
// preview of whatever Artwork already exists for a Target -- the
// published take if one exists, otherwise the most recent take of
// any status, otherwise absent entirely (no Artwork slot for this
// Target yet). Never affects what Generate does; purely a face to
// show before a producer clicks it.
export interface ArtworkPreview {
  artwork_id: string;
  take_id: string;
  published: boolean;
  approval_status: string;
}

export interface CreativeBriefResponse {
  character_id: string;
  character_name: string;
  category: string;
  scene_plan: ResolvedBibleStatus;
  style: ResolvedBibleStatus;
  appearance: ResolvedBibleStatus;
  composition: ResolvedBibleStatus;
  reference_set: ResolvedBibleStatus;
  quality_profile: ResolvedBibleStatus;
  providers: ArtworkProviderOption[];
  current_artwork: ArtworkPreview | null;
}

export interface GenerateForTargetRequest {
  character_id: string;
  category: string;
  scene_plan_id?: string | null;
  provider_id?: string | null;
  //: v1.28.0 -- "Artwork Take Studio", AI Prompt Editor. The one
  //: editable field on a governed prompt -- see the backend model's
  //: own docstring for why prompt/negative-prompt/style stay read-only.
  seed?: number | null;
}

export interface GenerateForTargetResponse {
  artwork_id: string;
  take_id: string;
  image_path: string;
  width: number;
  height: number;
  validation_passed: boolean;
  validation_reasons: string[];
  provider_id: string;
  provider_version: string;
  brief: CreativeBriefResponse;
}

export function getCreativeBrief(
  characterId: string,
  category: string,
  scenePlanId?: string | null,
): Promise<CreativeBriefResponse> {
  const params = new URLSearchParams({ character_id: characterId, category });
  if (scenePlanId) params.set("scene_plan_id", scenePlanId);

  return request<CreativeBriefResponse>(
    `/api/artwork-authoring/creative-brief?${params.toString()}`,
    { method: "GET" },
  );
}

export function generateForTarget(
  request_: GenerateForTargetRequest,
): Promise<GenerateForTargetResponse> {
  return postJson<GenerateForTargetResponse>(
    "/api/artwork-authoring/generate-for-target",
    request_,
  );
}

// --------------------------------------------------------------------
// v1.6.6 -- "Scene Illustration Generation". The parallel production
// path alongside the Character Artwork Target flow above: targets a
// Book's own SceneArtwork slot instead of a per-Character Artwork
// slot. Deliberately mirrors the Character Target types/functions
// above field-for-field (list targets -> resolve brief -> generate)
// so the Studio's Generation Mode toggle can reuse the same Result
// Card / History UI for both modes.

export interface SceneParticipant {
  id: string;
  name: string;
  /** v1.17.0 -- "Visual Reference-Driven Scene Generation". When set,
   * this participant has a published Character Artwork reference set
   * that scene generation will send to the provider as an Identity
   * Lock anchor. `reference_take_id` is one representative published
   * take (for a thumbnail); `reference_role` is that asset's role
   * label (e.g. "front_portrait"). All three are null when the
   * Character has no reference set yet -- absence is expected during
   * Character Bootstrap, not an error. */
  reference_set_id: string | null;
  reference_take_id: string | null;
  reference_role: string | null;
}

export interface ScenePageContext {
  book_id: string | null;
  book_title: string | null;
  page_number: number | null;
  layout_name: string | null;
}

export interface SceneIllustrationOption {
  scene_id: string;
  scene_name: string;
  scene_artwork_id: string;
  participants: SceneParticipant[];
  page_context: ScenePageContext;
}

export interface SceneIllustrationBriefResponse {
  scene_id: string;
  scene_name: string;
  scene_artwork_id: string;
  participants: SceneParticipant[];
  page_context: ScenePageContext;
  style: ResolvedBibleStatus;
  composition: ResolvedBibleStatus;
  quality_profile: ResolvedBibleStatus;
  providers: ArtworkProviderOption[];
  current_artwork: ArtworkPreview | null;
}

export interface GenerateForSceneTargetRequest {
  scene_artwork_id: string;
  provider_id?: string | null;
}

export interface GenerateForSceneTargetResponse {
  scene_artwork_id: string;
  take_id: string;
  image_path: string;
  width: number;
  height: number;
  validation_passed: boolean;
  validation_reasons: string[];
  provider_id: string;
  provider_version: string;
  brief: SceneIllustrationBriefResponse;
}

export function listSceneIllustrationTargets(): Promise<SceneIllustrationOption[]> {
  return request<SceneIllustrationOption[]>(
    "/api/artwork-authoring/scene-illustration/targets",
    { method: "GET" },
  );
}

export function getSceneIllustrationBrief(
  sceneArtworkId: string,
): Promise<SceneIllustrationBriefResponse> {
  const params = new URLSearchParams({ scene_artwork_id: sceneArtworkId });

  return request<SceneIllustrationBriefResponse>(
    `/api/artwork-authoring/scene-illustration/brief?${params.toString()}`,
    { method: "GET" },
  );
}

export function generateForSceneTarget(
  request_: GenerateForSceneTargetRequest,
): Promise<GenerateForSceneTargetResponse> {
  return postJson<GenerateForSceneTargetResponse>(
    "/api/artwork-authoring/scene-illustration/generate",
    request_,
  );
}
