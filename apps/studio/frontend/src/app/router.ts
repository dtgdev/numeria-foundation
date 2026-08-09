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
  | { view: "frontdoor" }
  | { view: "cosmos" }
  | { view: "studio"; section: StudioSection }
  | { view: "task"; section: StudioSection };

const STUDIO_SECTION_IDS = new Set<string>(STUDIOS.map((studio) => studio.id));

/** v2.6.1 Task 1 -- "Opening the root URL must enter the Cosmos
 * Landing Experience... `/` should render or redirect to `/universe`
 * or the existing route that owns FocusCosmosShell." `/dashboard`
 * (Universe Mission Control's own real section id) keeps resolving to
 * "dashboard" -- "Do not send users directly to Canon Explorer unless
 * Canon Explorer is explicitly defined as the application-wide Studio
 * home," and it never was.
 *
 * v6.0.0 -- "Producer-First Architecture" split what used to be a
 * shared `/studio`+`/dashboard` branch: `/studio`, the app's own
 * recommended entry point after Cosmos, now resolves to
 * "production-center" instead of "dashboard". The PRD's core UX
 * principle -- "Creators think in outcomes, not departments" -- is a
 * question of what the *first* screen after Cosmos asks ("What would
 * you like to continue creating?" vs. a generic mission-control
 * summary). `/dashboard` itself is untouched and still reaches
 * Mission Control exactly as before, from the nav rail or a direct
 * link.
 *
 * Every other `/<id>` where `id` is a real `StudioSection` (from the
 * same `STUDIOS` registry `StudioNavigation` renders from) resolves
 * generically -- this is what makes "existing Studio deep links
 * continue to work" true for every section, not just the ones any
 * single PRD's "recommended route model" lists by name, without
 * hardcoding each one here.
 *
 * Anything else (a typo, an old bookmark, a path this release never
 * heard of) falls back to the front door (v7.3.0 -- see below) rather
 * than an arbitrary Studio section landing silently on whatever
 * `activeSection` happened to default to. */
export function resolveRoute(pathname: string): ResolvedRoute {
  const path = pathname.replace(/\/+$/, "") || "/";

  // v7.3.0 -- "Intelligent Studio Front Door". `/` now resolves to
  // the calm, single-intent-box front door (PRD: "This should become
  // the preferred creator entry point") -- `/universe` remains its
  // own explicit, undiminished path straight to the Cosmos landing
  // experience (nothing about Cosmos was removed, replaced, or even
  // touched; only which URL is the default landing changed).
  if (path === "/") {
    return { view: "frontdoor" };
  }

  if (path === "/universe") {
    return { view: "cosmos" };
  }

  if (path === "/studio") {
    return { view: "studio", section: "production-center" };
  }

  if (path === "/dashboard") {
    return { view: "studio", section: "dashboard" };
  }

  // v7.5.0 -- "Intelligent Task Workspace". `/task/<section>` is the
  // Task Workspace's own route, checked before the generic `/<section>`
  // match below so `/task/artwork` never gets mistaken for a literal
  // (non-existent) "task" StudioSection -- it opens the same "artwork"
  // Studio content, just inside the lighter Task Workspace shell rather
  // than full Studio navigation. Entity focus is carried the same way
  // every other route here carries it: `selectEntity()` beforehand,
  // never an id in the URL (see this file's own docstring).
  if (path.startsWith("/task/")) {
    const taskCandidate = path.slice(6);
    if (STUDIO_SECTION_IDS.has(taskCandidate)) {
      return { view: "task", section: taskCandidate as StudioSection };
    }
    return { view: "frontdoor" };
  }

  const candidate = path.slice(1);
  if (STUDIO_SECTION_IDS.has(candidate)) {
    return { view: "studio", section: candidate as StudioSection };
  }

  return { view: "frontdoor" };
}
