import { useSyncExternalStore } from "react";

import { STUDIOS, type StudioSection } from "./StudioRegistry";

/**
 * v2.6.1 -- "Cosmos as the Default Numeria Entry Point". This app has
 * never had real URL routing -- every Studio navigates via local
 * React state (`StudioContext`'s `activeSection`), not per-page URLs
 * (see the note left in `CharacterStudio.tsx`'s tab-navigation state:
 * "no React Router/URL query-param infrastructure exists anywhere in
 * this app"). The PRD asks for real browser URL behavior at the root
 * (refresh persistence, Back/Forward, deep links, new-tab opens) --
 * that genuinely doesn't exist anywhere to reuse. Per the PRD's own
 * instruction ("Use the routing approach already supported by the
 * application. Do not introduce a second routing framework"), this is
 * the *first* routing framework, not a second one: a small, dependency
 * -free wrapper over the browser's native History API, matching this
 * app's existing convention of hand-rolled state/navigation (no
 * external router, no external state-management library) rather than
 * pulling in react-router or similar.
 */

type Listener = () => void;

let listeners: Listener[] = [];

function getSnapshot(): string {
  return window.location.pathname;
}

function getServerSnapshot(): string {
  return "/";
}

function subscribe(listener: Listener): () => void {
  listeners = [...listeners, listener];
  return () => {
    listeners = listeners.filter((entry) => entry !== listener);
  };
}

function notify() {
  for (const listener of listeners) {
    listener();
  }
}

if (typeof window !== "undefined") {
  window.addEventListener("popstate", notify);
}

/** Navigate to a new path via `pushState` (or `replaceState`), then
 * notify every `useRoutePath()` subscriber -- `pushState`/
 * `replaceState` don't fire `popstate` themselves, so without this
 * explicit notify() call, in-app navigation would silently desync
 * from the URL until the next Back/Forward. A no-op if already on the
 * target path, both as a small optimization and as the guard that
 * keeps the two-way sync in `AppRouter.tsx` (URL -> activeSection,
 * activeSection -> URL) from ever looping. */
export function navigate(path: string, options?: { replace?: boolean }): void {
  if (typeof window === "undefined") {
    return;
  }
  if (path === getSnapshot()) {
    return;
  }
  if (options?.replace) {
    window.history.replaceState(null, "", path);
  } else {
    window.history.pushState(null, "", path);
  }
  notify();
}

/** The current `window.location.pathname`, reactive to both
 * Back/Forward (`popstate`) and in-app `navigate()` calls. */
export function useRoutePath(): string {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}

export type ResolvedRoute =
  | { view: "cosmos" }
  | { view: "studio"; section: StudioSection };

const STUDIO_SECTION_IDS = new Set<string>(STUDIOS.map((studio) => studio.id));

/** v2.6.1 Task 1 -- "Opening the root URL must enter the Cosmos
 * Landing Experience... `/` should render or redirect to `/universe`
 * or the existing route that owns FocusCosmosShell." `/studio`
 * (Task 2's recommended entry point) and `/dashboard` (its own
 * recommended initial destination, and Universe Mission Control's own
 * real section id) both resolve to the "dashboard" section -- "Do not
 * send users directly to Canon Explorer unless Canon Explorer is
 * explicitly defined as the application-wide Studio home," and it
 * never was.
 *
 * Every other `/<id>` where `id` is a real `StudioSection` (from the
 * same `STUDIOS` registry `StudioNavigation` renders from) resolves
 * generically -- this is what makes "existing Studio deep links
 * continue to work" true for all 22 sections, not just the 5 the
 * PRD's own "recommended route model" lists by name, without
 * hardcoding each one here.
 *
 * Anything else (a typo, an old bookmark, a path this release never
 * heard of) falls back to Cosmos -- the new front door -- rather than
 * an arbitrary Studio section landing silently on whatever
 * `activeSection` happened to default to. */
export function resolveRoute(pathname: string): ResolvedRoute {
  const path = pathname.replace(/\/+$/, "") || "/";

  if (path === "/" || path === "/universe") {
    return { view: "cosmos" };
  }

  if (path === "/studio" || path === "/dashboard") {
    return { view: "studio", section: "dashboard" };
  }

  const candidate = path.slice(1);
  if (STUDIO_SECTION_IDS.has(candidate)) {
    return { view: "studio", section: candidate as StudioSection };
  }

  return { view: "cosmos" };
}
