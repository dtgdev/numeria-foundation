/** Studio Draft Lane: client for `/api/workspaces/{workspace}/drafts/*`.
 *
 * Every call sends the session cookie (`credentials: "include"`). Errors
 * keep the HTTP status and the backend's `detail` object, so the sync
 * engine can tell a sync conflict from a lost session, and screens can
 * show the backend's own message (F1). */

import { extractErrorMessage } from "./httpError";

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://127.0.0.1:8001";

export type DraftKind = "character" | "scene" | "story-blueprint" | "learning-block" | "scene-context";

export interface DraftTarget {
  canon_id: string;
  path?: string | null;
  base_sha256: string;
}

export interface RevisionKey {
  device_id: string;
  device_revision: number;
  content_sha256: string;
}

export interface ServerDraftSummary {
  id: string;
  kind: DraftKind;
  title: string;
  server_revision: number;
  updated_at: string;
  created_at: string;
  discarded_at: string | null;
  target: DraftTarget | null;
  promotion: { key: string; state: string; canon_ids?: string[] } | null;
}

export interface ServerDraft extends ServerDraftSummary {
  content: unknown;
  content_sha256: string;
}

export interface PromotionResult {
  state: "committed";
  key: string;
  canon_ids: string[];
  records: { path: string; kind: string; sha256: string | null }[];
  result: unknown;
  replayed: boolean;
}

export interface PromotionOutcome {
  state: "committed" | "failed" | "in_progress" | "not_started" | "needs_review";
  key: string;
  canon_ids?: string[];
  result?: unknown;
  /** null: unknown (the ledger couldn't be read). */
  reserved?: boolean | null;
  error?: { code?: string; message?: string };
}

export class DraftApiError extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly detail: Record<string, unknown> | null;

  constructor(message: string, status: number, detail: Record<string, unknown> | null) {
    super(message);
    this.name = "DraftApiError";
    this.status = status;
    this.detail = detail;
    this.code = detail && typeof detail.code === "string" ? detail.code : null;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const payload = (await response.json().catch(() => null)) as unknown;
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload && typeof (payload as { detail: unknown }).detail === "object"
        ? ((payload as { detail: Record<string, unknown> }).detail ?? null)
        : null;
    throw new DraftApiError(extractErrorMessage(payload, response), response.status, detail);
  }
  return payload as T;
}

const base = (workspace: string) => `/api/workspaces/${encodeURIComponent(workspace)}/drafts`;

export function listServerDrafts(workspace: string, discarded = false): Promise<ServerDraftSummary[]> {
  return request(`${base(workspace)}${discarded ? "?discarded=true" : ""}`);
}

export function getServerDraft(workspace: string, id: string): Promise<ServerDraft> {
  return request(`${base(workspace)}/${id}`);
}

export function getEditBase(workspace: string, canonId: string): Promise<DraftTarget> {
  return request(`${base(workspace)}/base?canon_id=${encodeURIComponent(canonId)}`);
}

export function syncServerDraft(
  workspace: string,
  id: string,
  body: {
    kind: DraftKind;
    title: string;
    content: unknown;
    revision_key: RevisionKey;
    base_server_revision: number;
    target?: DraftTarget | null;
  },
): Promise<{ server_revision: number; deduplicated: boolean }> {
  return request(`${base(workspace)}/${id}`, { method: "PUT", body: JSON.stringify(body) });
}

export function discardServerDraft(workspace: string, id: string): Promise<ServerDraftSummary> {
  return request(`${base(workspace)}/${id}/discard`, { method: "POST" });
}

export function restoreServerDraft(workspace: string, id: string): Promise<ServerDraftSummary> {
  return request(`${base(workspace)}/${id}/restore`, { method: "POST" });
}

export function promoteServerDraft(
  workspace: string,
  id: string,
  key: string,
  draftRevision: number,
): Promise<PromotionResult> {
  return request(`${base(workspace)}/${id}/promote`, {
    method: "POST",
    body: JSON.stringify({ key, draft_revision: draftRevision }),
  });
}

export function getPromotionOutcome(workspace: string, id: string, key: string): Promise<PromotionOutcome> {
  return request(`${base(workspace)}/${id}/promotions/${encodeURIComponent(key)}`);
}
