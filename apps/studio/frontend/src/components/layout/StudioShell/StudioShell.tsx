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
              {activeSection === "world"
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
            {toolbar}
            {refreshAction}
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
