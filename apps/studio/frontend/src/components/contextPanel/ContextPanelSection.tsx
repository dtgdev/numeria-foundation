import type { PropsWithChildren } from "react";

import "./ContextPanelSection.css";

/** v1.14.1 -- "Progressive Disclosure Context Panel". The spec's
 * `ContextPanelSection`: "Each section is independently collapsible,"
 * rendered with a chevron + title, matching the mockup:
 * "▼ Status / Published / -- / ▶ Dependencies / -- / ▶ Activity."
 * Purely presentational and controlled -- expand/collapse state lives
 * in the parent `ContextPanel` (so Expand All/Collapse All keyboard
 * shortcuts can drive every section at once). */
export interface ContextPanelSectionProps {
  title: string;
  expanded: boolean;
  onToggle: () => void;
}

export default function ContextPanelSection({
  title,
  expanded,
  onToggle,
  children,
}: PropsWithChildren<ContextPanelSectionProps>) {
  return (
    <div className="context-panel-section">
      <button
        type="button"
        className="context-panel-section-toggle"
        onClick={onToggle}
        aria-expanded={expanded}
      >
        <span className={`context-panel-chevron ${expanded ? "context-panel-chevron-open" : ""}`}>
          &rsaquo;
        </span>
        {title}
      </button>

      {expanded && <div className="context-panel-section-body">{children}</div>}
    </div>
  );
}
