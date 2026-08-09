import { useEffect } from "react";

import { useStudio } from "../hooks";
import StudioApplication from "../StudioApplication";
import CosmosLandingRoute from "./CosmosLandingRoute";
import FrontDoor from "../intelligence/FrontDoor";
import TaskWorkspace from "../intelligence/TaskWorkspace";
import { navigate, resolveRoute, useRoutePath } from "./router";

/**
 * v2.6.1 -- "Cosmos as the Default Numeria Entry Point". The single
 * place that decides, per the current URL, whether to mount the
 * full-viewport standalone Cosmos or the docked Studio shell -- and
 * keeps the URL and `StudioContext`'s own `activeSection` state in
 * sync in both directions, so Studio's existing state-driven
 * navigation (see `router.ts`'s own docstring on why there's no
 * external router here) behaves like real routing without being
 * replaced by one.
 */
export default function AppRouter() {
  const pathname = useRoutePath();
  const route = resolveRoute(pathname);
  const { activeSection, setActiveSection } = useStudio();

  // URL -> state: landing on (or Back/Forward-ing to) a Studio path
  // sets the section `StudioContext` already drives every Studio's
  // rendering from. `route` is a pure function of `pathname`
  // (`resolveRoute`), so depending on `[pathname]` alone is
  // equivalent to depending on `route.view`/`route.section` directly.
  useEffect(() => {
    if (route.view === "studio" && route.section !== activeSection) {
      setActiveSection(route.section);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname]);

  // state -> URL: switching sections from inside Studio (nav rail,
  // "Open Entity" jumps, etc.) pushes the matching URL, so refresh/
  // Back/Forward/deep-link/new-tab all agree with whatever's on
  // screen -- "Root-page browser behavior" acceptance criteria,
  // extended to every Studio section, not just the root route.
  // `navigate()`'s own same-path guard (see router.ts) is what stops
  // this from fighting the effect above: landing here *because* the
  // URL changed re-requests the same canonical path and is a no-op.
  useEffect(() => {
    if (route.view !== "studio") {
      return;
    }
    // "/studio" and "/dashboard" are declared, intentional aliases
    // for the same "dashboard" section (see router.ts's own
    // `resolveRoute`) -- landing on either one replaces itself with
    // the canonical "/dashboard" instead of leaving the alias in the
    // address bar, an intentional redirect rather than an ambiguous
    // second history entry.
    navigate(`/${activeSection}`, { replace: pathname === "/studio" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeSection]);

  if (route.view === "frontdoor") {
    return <FrontDoor />;
  }

  if (route.view === "cosmos") {
    return <CosmosLandingRoute />;
  }

  if (route.view === "task") {
    return <TaskWorkspace section={route.section} />;
  }

  return <StudioApplication />;
}
