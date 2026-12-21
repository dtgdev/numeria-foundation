/** Client for `/api/auth/*` (v0.83.0 -- "Authentication"). Mirrors
 * `api/workspaceMembers.ts`'s fetch-wrapper/`ApiError` convention, with
 * one addition every call here needs and no prior endpoint did:
 * `credentials: "include"` -- the whole point of this release is a
 * cookie the browser holds and sends back automatically, and `fetch`
 * omits cookies on cross-origin requests unless told otherwise (the
 * frontend on `localhost:517x` and this API on `127.0.0.1:8001` are
 * different origins even though both run on the same machine). */

import { extractErrorMessage } from "./httpError";

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://127.0.0.1:8001";

export class ApiError extends Error {}

async function request<TResponse>(
  path: string,
  init?: RequestInit,
): Promise<TResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  if (response.status === 204) {
    return undefined as TResponse;
  }

  const payload = (await response.json()) as
    | TResponse
    | { detail?: string };

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? payload.detail
        : undefined;

    // Object details ({code, message}) from the Canon write guard and
    // cross-site check read the same way as everywhere else (F1).
    throw new ApiError(
      typeof detail === "string" ? detail : extractErrorMessage(payload, response),
    );
  }

  return payload as TResponse;
}

export interface UserSummary {
  id: string;
  display_name: string;
  email: string;
}

/** The signed-in session's `User`, or `null` if signed out -- never
 * throws for the signed-out case (the backend's `GET /me` returns
 * `null` with a `200`, not a `401`, precisely so this can be called
 * unconditionally on every app load without a try/catch). */
export function getCurrentUser(): Promise<UserSummary | null> {
  return request<UserSummary | null>("/api/auth/me");
}

/** Every active `User` in the Canon -- the sign-in dialog's entire
 * data source. */
export function listKnownUsers(): Promise<UserSummary[]> {
  return request<UserSummary[]>("/api/auth/users");
}

/** Resolves `identifier` (an id or email) to an active `User` and
 * sets the session cookie -- no password, ever. Throws `ApiError` if
 * the identifier doesn't resolve to a real, active `User`. */
export function login(identifier: string): Promise<UserSummary> {
  return request<UserSummary>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ identifier }),
  });
}

export function logout(): Promise<void> {
  return request<void>("/api/auth/logout", { method: "POST" });
}
