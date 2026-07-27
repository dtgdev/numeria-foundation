import type {
  PropsWithChildren,
  ReactNode,
} from "react";

import StudioInspector from
  "../StudioInspector/StudioInspector";

import StudioNavigation from
  "../StudioNavigation/StudioNavigation";

import type {
  StudioSection,
} from "../StudioNavigation/StudioNavigation";

import "./StudioShell.css";

interface StudioShellProps {
  activeSection: StudioSection;
  onSectionChange: (section: StudioSection) => void;
  inspectorTitle: string;
  inspectorDescription?: string;
  inspectorContent?: ReactNode;
  inspectorActions?: ReactNode;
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
  inspectorTitle,
  inspectorDescription,
  inspectorContent,
  inspectorActions,
  toolbar,
  refreshAction,
  contextSelector,
  accountControl,
  children,
}: PropsWithChildren<StudioShellProps>) {
  return (
    <div className="genesis-shell">
      <StudioNavigation
        activeSection={activeSection}
        onSelect={onSectionChange}
      />

      <section className="genesis-workspace">
        <header className="genesis-toolbar">
          <div>
            <p>NUMERIA STUDIO</p>
            <h1>
              {activeSection === "workspace"
                ? "Workspace Studio"
                : activeSection === "world"
                  ? "World Studio"
                  : activeSection === "characters"
                    ? "Character Studio"
                    : activeSection === "relationships"
                      ? "Relationship Studio"
                      : activeSection === "artwork"
                        ? "Artwork Studio"
                        : "Canon Explorer"}
            </h1>
          </div>

          <div className="genesis-toolbar-actions">
            {contextSelector}
            {toolbar}
            {refreshAction}
            {accountControl}
          </div>
        </header>

        <main className="genesis-canvas">
          {children}
        </main>
      </section>

      <StudioInspector
        title={inspectorTitle}
        description={inspectorDescription}
        actions={inspectorActions}
      >
        {inspectorContent}
      </StudioInspector>
    </div>
  );
}
