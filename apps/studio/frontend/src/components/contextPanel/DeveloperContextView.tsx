import type { DeveloperSectionModel } from "../../shared/contextPanel/contextPanelProfile";
import ContextPanelSection from "./ContextPanelSection";

/** v1.14.1 -- "Progressive Disclosure Context Panel". Developer Mode:
 * "Available only when Developer Mode is enabled... This is never
 * shown to creators by default." Rendered as one outer "Developer"
 * `ContextPanelSection` (so it participates in Expand All/Collapse
 * All like everything else) wrapping the six sub-blocks the spec
 * names: Canonical Data, Relationships, Entity IDs, Source Path,
 * Diagnostics, Raw JSON. All six reuse data this app already fetches
 * for the selected entity (`selectedEntity.data`,
 * `neighborData.relationships`) -- nothing new is requested from the
 * backend just because Developer Mode is on. */
export interface DeveloperContextViewProps {
  sections: DeveloperSectionModel[];
  expanded: boolean;
  onToggle: () => void;
}

export default function DeveloperContextView({ sections, expanded, onToggle }: DeveloperContextViewProps) {
  if (sections.length === 0) return null;

  return (
    <ContextPanelSection title="Developer" expanded={expanded} onToggle={onToggle}>
      {sections.map((section) => (
        <div key={section.id} className="context-panel-developer-block">
          <span className="context-panel-compact-label">{section.title}</span>
          {section.raw !== undefined ? (
            <pre className="context-panel-raw">{section.raw}</pre>
          ) : section.rows && section.rows.length > 0 ? (
            <ul className="context-panel-rows">
              {section.rows.map((row) => (
                <li key={row.id} className="context-panel-static-row">
                  <span>{row.label}</span>
                  <code>{row.value}</code>
                </li>
              ))}
            </ul>
          ) : (
            <p className="context-panel-empty">{section.emptyMessage}</p>
          )}
        </div>
      ))}
    </ContextPanelSection>
  );
}
