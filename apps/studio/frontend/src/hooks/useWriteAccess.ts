import { useContext } from "react";

import type { CanonCapability } from "../api/canonAccess";
import { writeBlockedReason } from "../api/writeGate";
import type { AccessStatus } from "../api/writeGate";
import type { CanonAccess } from "../api/canonAccess";

/** A control that needs several capabilities is blocked by the first missing one. */
function firstReason(
  access: CanonAccess | null,
  status: AccessStatus,
  requires: CanonCapability | readonly CanonCapability[],
): string | null {
  const needed = typeof requires === "string" ? [requires] : requires;
  for (const capability of needed) {
    const reason = writeBlockedReason(access, status, capability);
    if (reason) return reason;
  }
  return null;
}
import { CanonAccessContext } from "../state/canonAccessValue";

/** C3: `reason(capability)` is why a write control is disabled, or `null`
 * when the session may use it. Outside the provider (isolated component
 * tests) everything counts as still loading, so writes stay disabled. */
export default function useWriteAccess() {
  const context = useContext(CanonAccessContext);
  const access = context?.access ?? null;
  const status = context?.status ?? "loading";
  return {
    status,
    reason: (requires: CanonCapability | readonly CanonCapability[]) => firstReason(access, status, requires),
    blocked: (requires: CanonCapability | readonly CanonCapability[]) => firstReason(access, status, requires) !== null,
    /** Props for a native write control (file input, select, ...):
     * `<input {...writeAccess.control("canon.write", busy)} />`. */
    control: (requires: CanonCapability | readonly CanonCapability[], disabled = false) => {
      const reason = firstReason(access, status, requires);
      return {
        disabled: disabled || reason !== null,
        title: reason ?? undefined,
        "data-requires": typeof requires === "string" ? requires : requires.join(" "),
      };
    },
  };
}
