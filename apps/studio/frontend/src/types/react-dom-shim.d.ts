/**
 * v2.2.0 -- narrow ambient shim for `createPortal`.
 *
 * `@types/react-dom` 19.2.3 declares its root export (`.`) via an
 * `exports` map with only a `types` condition and no matching runtime
 * `types`/`typings` field on `react-dom` itself, which this repo's
 * `moduleResolution: "bundler"` setting fails to resolve (`TS2307:
 * Cannot find module 'react-dom'`) even though Vite resolves the real
 * `react-dom` package fine at dev/build time -- a real tsc/DefinitelyTyped
 * packaging gap for this dependency pairing, not a mistake in how
 * `FocusCosmosShell.tsx` imports it. Rather than downgrade
 * `moduleResolution` (a change with a much larger blast radius across
 * this whole app) or restructure the render to avoid a portal (which
 * is what the accessibility requirement -- marking the StudioShell
 * `inert` while Focus Cosmos is open -- actually needs), this
 * declares just the one function this codebase uses.
 */
declare module "react-dom" {
  import type { ReactNode } from "react";

  export function createPortal(
    children: ReactNode,
    container: Element | DocumentFragment,
    key?: string | null,
  ): ReactNode;
}
