import type {
  PropsWithChildren,
  ReactNode,
} from "react";

import StudioNavigation from
  "../StudioNavigation/StudioNavigation";

import type {
  StudioSection,
} from "../StudioNavigation/StudioNavigation";

import { getStudio } from "../../../app/StudioRegistry";

import ContextBanner from "../ContextBanner/ContextBanner";
import SpaceNavigation from "../SpaceNavigation/SpaceNavigation";
import NavigatorRail from "../../workspace/NavigatorRail";

import "./StudioShell.css";

/** v1.10.1 -- "Dashboard Accuracy and Visual Polish". The shell
 * header used to be a hand-maintained ternary chain covering only 5
 * of ~20 `StudioSection`s; every other section (including
 * "dashboard") silently fell through to the "canon" section's own
 * "Canon Explorer" label -- an identity conflict flagged directly
 * against the Universe Dashboard ("the page content is the Universe
 * Dashboard, but the main shell heading still reads Canon
 * Explorer"). A handful of sections keep bespoke shell copy that
 * intentionally differs from their `StudioRegistry` nav `title`
 * (e.g. "canon" itself is deliberately still "Canon Explorer" here,
 * matching the "Open in Canon Explorer" action elsewhere); everything
 * else now falls back to the single source of truth,
 * `getStudio(id).title`, so a newly registered Studio can never again
 * silently inherit an unrelated section's heading. */
const SHELL_HEADING_OVERRIDES: Partial<Record<StudioSection, string>> = {
  workspace: "Workspace Studio",
  world: "World Studio",
  characters: "Character Studio",
  relationships: "Relationship Studio",
  // v7.10.0 -- "The Art Department". Kept as an explicit override
  // (not just deleted to fall through to `getStudio("artwork").title`)
  // so this file's own single-source-of-truth comment above stays
  // accurate about *why* an override exists here -- this section's
  // shell heading and its nav title are meant to read identically.
  artwork: "Art Department",
  canon: "Canon Explorer",
  dashboard: "Universe Dashboard",
};

function shellHeading(activeSection: StudioSection): string {
  return (
    SHELL_HEADING_OVERRIDES[activeSection] ??
    getStudio(activeSection)?.title ??
    "Canon Explorer"
  );
}

interface StudioShellProps {
  activeSection: StudioSection;
  onSectionChange: (section: StudioSection) => void;
  /** v1.14.1 -- "Progressive Disclosure Context Panel". Replaces the
   * old `inspectorTitle`/`inspectorDescription`/`inspectorContent`/
   * `inspectorActions` props (the always-visible `StudioInspector`
   * they fed no longer exists). `StudioApplication` builds a single
   * `<ContextPanel .../>` element and passes it through here --
   * `StudioShell` stays agnostic about what's inside it, same as
   * `toolbar`/`contextSelector`/`accountControl` below. */
  contextPanel: ReactNode;
  toolbar?: ReactNode;
  /** Always rendered in the header, regardless of `activeSection` --
   * unlike `toolbar` (which StudioApplication swaps per-section), this
   * slot is for actions that apply globally across every Studio. Used
   * for the "Refresh Canon" action: content authored by directly
   * editing knowledge/**\/entity.yaml (the normal way most of this
   * project's real Canon content gets written) isn't visible in a
   * running Studio session until the backend's cached graph is
   * refreshed, and that's true no matter which Studio tab is open. */
  refreshAction?: ReactNode;
  /** v0.79.0 -- "Workspace & Project Studio". The Workspace/Project
   * selector (two dropdowns) -- same "always rendered regardless of
   * `activeSection`" contract as `refreshAction` above, per the
   * brief's "the selector belongs permanently in the shell." Kept as
   * a separate slot (rather than folded into `refreshAction`) so
   * each stays a single-purpose prop `StudioApplication` composes
   * independently. */
  contextSelector?: ReactNode;
  /** v0.83.0 -- "Authentication". The sign-in/"Signed in as ..."
   * control (`AccountControl`) -- same "always rendered regardless
   * of `activeSection`" contract as `contextSelector`/`refreshAction`
   * above, since a signed-in session applies Studio-wide, not to one
   * section. Kept as its own slot rather than folded into either
   * existing one so `StudioApplication` keeps composing each
   * concern independently. */
  accountControl?: ReactNode;
}

export default function StudioShell({
  activeSection,
  onSectionChange,
  contextPanel,
  toolbar,
  refreshAction,
  contextSelector,
  accountControl,
  children,
}: PropsWithChildren<StudioShellProps>) {
  // v4.26.0 -- "Creative Campus" atmosphere: a per-department class
  // on the shell drives a subtle background wash (see
  // StudioShell.css) so each Studio feels like a different building
  // on the same campus -- atmosphere, never graphics.
  const department = getStudio(activeSection)?.group ?? "discover";

  return (
    <div className={`genesis-shell genesis-shell-dept-${department}`}>
      <StudioNavigation
        activeSection={activeSection}
        onSelect={onSectionChange}
      />

      {/* v1.14.0 -- "Unified Creative Workspace". The spec's core
         requirement: "The Project Navigator becomes persistent
         across ALL Studios," not just the Dashboard it was mounted
         on in v1.13.0. Self-contained (reads `useStudio()` itself),
         collapsible so it doesn't dominate every Studio's canvas. */}
      <NavigatorRail />

      <section className="genesis-workspace">
        <header className="genesis-toolbar">
          <div>
            <p>NUMERIA STUDIO</p>
            <h1>{shellHeading(activeSection)}</h1>
          </div>

          <div className="genesis-toolbar-actions">
            {contextSelector}
            {toolbar}
            {refreshAction}
            {accountControl}
          </div>
        </header>

        {/* Studio Navigation Consolidation: the current space's own
           sections, so the rail itself stays at exactly five spaces. */}
        <SpaceNavigation
          activeSection={activeSection}
          onSelect={onSectionChange}
        />

        <ContextBanner />

        <main className="genesis-canvas">
          {children}
        </main>
      </section>

      {contextPanel}
    </div>
  );
}
