import { createContext } from "react";

import type { CanonAccess } from "../api/canonAccess";

/** C3: the shared Canon access state; provided by `CanonAccessProvider`. */
export interface CanonAccessContextValue {
  access: CanonAccess | null;
  status: "loading" | "ready" | "unavailable";
  refresh: () => void;
}

export const CanonAccessContext = createContext<CanonAccessContextValue | null>(null);
