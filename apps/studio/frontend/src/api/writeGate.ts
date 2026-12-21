/** C3: whether a write control needing `capability` may be used, and if
 * not, the reason shown on it. Pure, so it's unit-tested directly. */
import type { CanonAccess, CanonCapability } from "./canonAccess";

export type AccessStatus = "loading" | "ready" | "unavailable";

const ACTION_TEXT: Record<CanonCapability, string> = {
  "canon.write": "change Canon",
  "media.generate": "generate media",
  "media.approve": "approve or review media",
  "media.publish": "publish or release",
  "members.manage": "manage workspace members",
};

export function writeBlockedReason(
  access: CanonAccess | null,
  status: AccessStatus,
  capability: CanonCapability,
): string | null {
  if (status === "loading") return "Checking what you can change…";
  if (status === "unavailable" || !access) return "Couldn't check what you can change; try reloading.";
  if (!access.signed_in) return "Sign in to make changes.";
  if (!access.ready) return "Canon changes are off until Canon access is set up.";
  if (!access.capabilities.includes(capability)) return `You don't have permission to ${ACTION_TEXT[capability]}.`;
  return null;
}
