/**
 * Canon Write Access Hardening C3: what the signed-in session may change,
 * shared by every screen so write controls can be disabled up front.
 *
 * Loaded from `GET /api/auth/canon-access` (the same rules the backend's
 * Canon write guard enforces: capabilities in the governing workspace),
 * and re-checked whenever the account changes. While it's loading, or if
 * it can't be loaded, every write control stays disabled: the backend
 * would refuse anyway, and a control that looks usable but isn't is
 * worse than one that says why.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import type { PropsWithChildren } from "react";

import { getCanonAccess } from "../api/canonAccess";
import type { CanonAccess } from "../api/canonAccess";
import useAuth from "../hooks/useAuth";

import { CanonAccessContext } from "./canonAccessValue";
import type { CanonAccessContextValue } from "./canonAccessValue";

export function CanonAccessProvider({ children }: PropsWithChildren) {
  const { user, status: authStatus } = useAuth();
  const [access, setAccess] = useState<CanonAccess | null>(null);
  const [status, setStatus] = useState<CanonAccessContextValue["status"]>("loading");
  const [generation, setGeneration] = useState(0);
  const refresh = useCallback(() => setGeneration((value) => value + 1), []);

  useEffect(() => {
    if (authStatus === "loading") return;
    let cancelled = false;
    setStatus("loading");
    getCanonAccess()
      .then((next) => {
        if (cancelled) return;
        setAccess(next);
        setStatus("ready");
      })
      .catch(() => {
        if (cancelled) return;
        setAccess(null);
        setStatus("unavailable");
      });
    return () => {
      cancelled = true;
    };
  }, [authStatus, user?.id, generation]);

  const value = useMemo(() => ({ access, status, refresh }), [access, status, refresh]);
  return <CanonAccessContext.Provider value={value}>{children}</CanonAccessContext.Provider>;
}
