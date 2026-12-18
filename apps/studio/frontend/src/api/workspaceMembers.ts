/** Client for `/api/workspaces/{id}/members`, `/transfer-ownership`,
 * and `/permissions/{user_id}` (v0.82.0 -- "Permissions Studio";
 * session-derived actor as of v0.83.0 -- "Authentication"). Mirrors
 * `api/workspaceStudio.ts`'s fetch-wrapper convention, with two
 * additions: the backend's write endpoints return a structured
 * `{code, message}` `detail` on 4xx responses (not a bare string,
 * unlike every other Studio endpoint so far) so the UI can react to
 * *which* rule was violated (e.g. `membership.error.final-owner`),
 * not just show prose -- see `ApiError` below; and every call sends
 * `credentials: "include"` so the `numeria_session` cookie
 * (`api/auth.ts`) rides along -- the backend now resolves the acting
 * user from that cookie instead of an `actor` query parameter, which
 * this client no longer sends at all. */

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://127.0.0.1:8001";

export class ApiError extends Error {
  code?: string;

  constructor(message: string, code?: string) {
    super(message);
    this.name = "ApiError";
    this.code = code;
  }
}

interface StructuredDetail {
  code?: string;
  message?: string;
}

async function request<TResponse>(
  path: string,
  init?: RequestInit,
): Promise<TResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  const payload = (await response.json()) as
    | TResponse
    | { detail?: string | StructuredDetail };

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? payload.detail
        : undefined;

    if (detail && typeof detail === "object") {
      throw new ApiError(
        detail.message ?? `Request failed: ${response.status}`,
        detail.code,
      );
    }

    throw new ApiError(
      typeof detail === "string"
        ? detail
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as TResponse;
}

export interface MemberDetail {
  membership_id: string;
  user_id: string;
  display_name: string;
  email: string;
  role: string;
  membership_status: string;
  capabilities: string[];
}

export interface TransferOwnershipResult {
  promoted: MemberDetail;
  demoted: MemberDetail | null;
}

export interface PermissionPreview {
  user_id: string;
  role: string | null;
  capabilities: string[];
  denied: string[];
}

export function listMembers(workspaceId: string): Promise<MemberDetail[]> {
  return request<MemberDetail[]>(`/api/workspaces/${workspaceId}/members`);
}

export function addMember(
  workspaceId: string,
  body: { user: string; role: string },
): Promise<MemberDetail> {
  return request<MemberDetail>(
    `/api/workspaces/${workspaceId}/members`,
    { method: "POST", body: JSON.stringify(body) },
  );
}

export function changeMemberRole(
  workspaceId: string,
  membershipId: string,
  role: string,
): Promise<MemberDetail> {
  return request<MemberDetail>(
    `/api/workspaces/${workspaceId}/members/${membershipId}`,
    { method: "PATCH", body: JSON.stringify({ role }) },
  );
}

export function removeMember(
  workspaceId: string,
  membershipId: string,
): Promise<MemberDetail> {
  return request<MemberDetail>(
    `/api/workspaces/${workspaceId}/members/${membershipId}`,
    { method: "DELETE" },
  );
}

export function transferOwnership(
  workspaceId: string,
  body: { to_user: string; demote_to: string },
): Promise<TransferOwnershipResult> {
  return request<TransferOwnershipResult>(
    `/api/workspaces/${workspaceId}/transfer-ownership`,
    { method: "POST", body: JSON.stringify(body) },
  );
}

export function getPermissionPreview(
  workspaceId: string,
  userId: string,
): Promise<PermissionPreview> {
  return request<PermissionPreview>(
    `/api/workspaces/${workspaceId}/permissions/${encodeURIComponent(userId)}`,
  );
}
