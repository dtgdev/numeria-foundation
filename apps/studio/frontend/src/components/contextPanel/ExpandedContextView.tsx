import type { EntityNeighbors } from "../../api";
import type { ContextSectionModel } from "../../shared/contextPanel/contextPanelProfile";
import type { SceneWorkspaceView } from "../../shared/navigator/navigatorProfile";
import ContextPanelSection from "./ContextPanelSection";
import ProductionSidebar from "../workspace/ProductionSidebar";
import ActivityTimeline from "../workspace/ActivityTimeline";
import DependencyPanel from "../workspace/DependencyPanel";

/** v1.14.1 -- "Progressive Disclosure Context Panel". Expanded mode:
 * "reveals richer production context," every section independently
 * collapsible via `ContextPanelSection`. Renders the full shared
 * section vocabulary (Status/Next Action/Dependencies/Related Assets/
 * Activity/Production/Metadata) -- the same seven shapes regardless of
 * which Studio is active, per the spec's "no Studio invents custom
 * layouts." A `search` filter (if non-empty) hides any section whose
 * title doesn't match, rather than filtering row-by-row -- simple,
 * predictable, and enough to satisfy "search within the panel" without
 * indexing every row's text. */
export interface ExpandedContextViewProps {
  statusSection: ContextSectionModel;
  nextActionSection: ContextSectionModel | null;
  relatedAssetsSection: ContextSectionModel;
  metadataSection: ContextSectionModel;
  sceneWorkspace: SceneWorkspaceView | null;
  neighborData: EntityNeighbors | null;
  search: string;
  expandedSections: Set<string>;
  onToggleSection: (id: string) => void;
}

function rowsList(section: ContextSectionModel) {
  if (section.rows.length === 0) {
    return <p className="context-panel-empty">{section.emptyMessage}</p>;
  }
  return (
    <ul className="context-panel-rows">
      {section.rows.map((row) => (
        <li key={row.id}>
          <button type="button" className="context-panel-row" onClick={row.onClick} disabled={!row.onClick}>
            <span>{row.label}</span>
            <span className={`context-panel-tone context-panel-tone-${row.tone ?? "neutral"}`}>
              {row.value}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export default function ExpandedContextView({
  statusSection,
  nextActionSection,
  relatedAssetsSection,
  metadataSection,
  sceneWorkspace,
  neighborData,
  search,
  expandedSections,
  onToggleSection,
}: ExpandedContextViewProps) {
  const matches = (title: string) =>
    !search.trim() || title.toLowerCase().includes(search.trim().toLowerCase());

  return (
    <>
      {matches(statusSection.title) && (
        <ContextPanelSection
          title={statusSection.title}
          expanded={expandedSections.has(statusSection.id)}
          onToggle={() => onToggleSection(statusSection.id)}
        >
          {rowsList(statusSection)}
        </ContextPanelSection>
      )}

      {nextActionSection && matches(nextActionSection.title) && (
        <ContextPanelSection
          title={nextActionSection.title}
          expanded={expandedSections.has(nextActionSection.id)}
          onToggle={() => onToggleSection(nextActionSection.id)}
        >
          {rowsList(nextActionSection)}
        </ContextPanelSection>
      )}

      {matches("Dependencies") && (
        <ContextPanelSection
          title="Dependencies"
          expanded={expandedSections.has("dependencies")}
          onToggle={() => onToggleSection("dependencies")}
        >
          {sceneWorkspace ? (
            <DependencyPanel usedBy={sceneWorkspace.usedBy} />
          ) : neighborData && neighborData.relationships.length > 0 ? (
            <p className="context-panel-empty">
              {neighborData.relationships.length} connected edge
              {neighborData.relationships.length === 1 ? "" : "s"}.
            </p>
          ) : (
            <p className="context-panel-empty">No known dependencies yet.</p>
          )}
        </ContextPanelSection>
      )}

      {matches(relatedAssetsSection.title) && (
        <ContextPanelSection
          title={relatedAssetsSection.title}
          expanded={expandedSections.has(relatedAssetsSection.id)}
          onToggle={() => onToggleSection(relatedAssetsSection.id)}
        >
          {rowsList(relatedAssetsSection)}
        </ContextPanelSection>
      )}

      {matches("Activity") && (
        <ContextPanelSection
          title="Activity"
          expanded={expandedSections.has("activity")}
          onToggle={() => onToggleSection("activity")}
        >
          <ActivityTimeline />
        </ContextPanelSection>
      )}

      {matches("Production") && (
        <ContextPanelSection
          title="Production"
          expanded={expandedSections.has("production")}
          onToggle={() => onToggleSection("production")}
        >
          <ProductionSidebar />
        </ContextPanelSection>
      )}

      {matches(metadataSection.title) && (
        <ContextPanelSection
          title={metadataSection.title}
          expanded={expandedSections.has(metadataSection.id)}
          onToggle={() => onToggleSection(metadataSection.id)}
        >
          {metadataSection.rows.length > 0 ? (
            <ul className="context-panel-rows">
              {metadataSection.rows.map((row) => (
                <li key={row.id} className="context-panel-static-row">
                  <span>{row.label}</span>
                  <code>{row.value}</code>
                </li>
              ))}
            </ul>
          ) : (
            <p className="context-panel-empty">{metadataSection.emptyMessage}</p>
          )}
        </ContextPanelSection>
      )}
    </>
  );
}
