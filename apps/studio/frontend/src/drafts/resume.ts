/** Home "Resume" → the screen that owns a draft.
 *
 * Home stores the draft to resume and fires an event; the screen's host
 * (the dialog owner, Story Studio or Book Studio) opens the right screen,
 * and that screen's `useDraftLane` picks the draft up by its scope. */

import type { DraftKind } from "../api/drafts";

const KEY = "numeria-studio.drafts.resume";
export const RESUME_EVENT = "numeria:resume-draft";

export interface ResumeRequest {
  id: string;
  kind: DraftKind;
  scope: string;
  targetId: string | null;
}

export function requestResume(request: ResumeRequest): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(request));
  } catch {
    // Storage blocked: the event below still reaches a mounted host.
  }
  window.dispatchEvent(new CustomEvent<ResumeRequest>(RESUME_EVENT, { detail: request }));
}

export function peekResume(): ResumeRequest | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as ResumeRequest) : null;
  } catch {
    return null;
  }
}

/** Take the pending resume if it belongs to ``scope``. */
export function takeResume(scope: string): ResumeRequest | null {
  const request = peekResume();
  if (!request || request.scope !== scope) return null;
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // ignore
  }
  return request;
}

/** Take the pending resume if it is for ``kind`` (create kinds: one screen each). */
export function takeResumeOfKind(kind: DraftKind): ResumeRequest | null {
  const request = peekResume();
  if (!request || request.kind !== kind) return null;
  return takeResume(request.scope);
}

/** Which Studio section hosts each kind's screen (Home "Resume" navigates there). */
export const KIND_SECTION: Record<DraftKind, string> = {
  character: "characters",
  scene: "stories",
  "story-blueprint": "stories",
  "learning-block": "books",
  "scene-context": "stories",
};

export const KIND_LABEL: Record<DraftKind, string> = {
  character: "Character",
  scene: "Scene",
  "story-blueprint": "Story blueprint",
  "learning-block": "Learning block",
  "scene-context": "Scene text",
};
