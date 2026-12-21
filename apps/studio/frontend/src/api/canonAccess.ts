/** `GET /api/auth/canon-access` (Canon Write Access Hardening C3): what the
 * signed-in session may change, checked the same way the backend's Canon
 * write guard checks it (capabilities in the governing workspace). */

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://127.0.0.1:8001";

export type CanonCapability =
  | "canon.write"
  | "media.generate"
  | "media.approve"
  | "media.publish"
  | "members.manage";

export interface CanonAccess {
  signed_in: boolean;
  ready: boolean;
  governing_workspace: string | null;
  capabilities: CanonCapability[];
  identity: string | null;
}

export async function getCanonAccess(): Promise<CanonAccess> {
  const response = await fetch(`${API_BASE_URL}/api/auth/canon-access`, { credentials: "include" });
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status} ${response.statusText}`);
  }
  return (await response.json()) as CanonAccess;
}

/** The notice the Studio shows next to the account control (C3). `null`
 * when the session can change Canon. */
export function canonAccessNotice(access: CanonAccess | null): string | null {
  if (!access) return null;
  if (!access.signed_in) return "Sign in to make changes.";
  if (!access.ready) return "Canon changes are off until Canon access is set up (run `forge canon access check`).";
  if (!access.capabilities.includes("canon.write")) {
    return access.capabilities.length > 0
      ? "You don't have permission to change Canon; some media actions are still available."
      : "You don't have permission to make changes in this workspace.";
  }
  return null;
}
