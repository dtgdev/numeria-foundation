import type { ContextSectionModel } from "../../shared/contextPanel/contextPanelProfile";
import type { SceneWorkspaceView } from "../../shared/navigator/navigatorProfile";
import ProductionSidebar from "../workspace/ProductionSidebar";
import DependencyPanel from "../workspace/DependencyPanel";

/** v1.14.1 -- "Progressive Disclosure Context Panel". Compact mode:
 * "displays only essential production information," rendered as flat,
 * non-collapsible blocks (no chevrons -- Compact is meant to be a
 * glance, Expanded is where independently-collapsible sections live).
 * Status/Next Action come from `contextPanelProfile.ts`; Production
 * status and Scene dependencies reuse the existing, already
 * self-contained v1.14.0 `ProductionSidebar`/`DependencyPanel`. */
export interface CompactContextViewProps {
  sections: ContextSectionModel[];
  sceneWorkspace: SceneWorkspaceView | null;
}

export default function CompactContextView({ sections, sceneWorkspace }: CompactContextViewProps) {
  return (
    <>
      {sections.map((section) => (
        <div key={section.id} className="context-panel-compact-block">
          <span className="context-panel-compact-label">{section.title}</span>
          {section.rows.length > 0 ? (
            <ul className="context-panel-compact-rows">
              {section.rows.map((row) => (
                <li key={row.id}>
                  <span>{row.label}</span>
                  <span className={`context-panel-tone context-panel-tone-${row.tone ?? "neutral"}`}>
                    {row.value}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="context-panel-empty">{section.emptyMessage}</p>
          )}
        </div>
      ))}

      <ProductionSidebar />

      {sceneWorkspace && sceneWorkspace.usedBy.length > 0 && (
        <div className="context-panel-compact-block">
          <span className="context-panel-compact-label">Dependencies</span>
          <DependencyPanel usedBy={sceneWorkspace.usedBy} />
        </div>
      )}
    </>
  );
}
