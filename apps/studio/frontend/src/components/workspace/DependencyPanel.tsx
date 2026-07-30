import useStudio from "../../hooks/useStudio";
import type { DependencyRef } from "../../shared/navigator/navigatorProfile";

import "./DependencyPanel.css";

/** v1.14.0 -- "Unified Creative Workspace". The spec's "Live
 * Dependency Panel": "Depends On" / "Used By" for any production
 * object, "so publishing impact is visible before a creator changes
 * it." Purely presentational -- callers pass in `DependencyRef[]`
 * lists already resolved by `navigatorProfile.resolveSceneWorkspace()`
 * (v1.13.0) or an equivalent resolver; this component only renders
 * them consistently so every Studio that adopts it looks identical
 * (spec's "no Studio-specific styling").
 *
 * Currently wired into Scene Planning Studio's Scene Workspace card
 * (replacing that card's own inline chip list) for the "Used By" side
 * -- "Depends On" is left empty there today because a ScenePlan's own
 * governed inputs (Scene/Characters/Location) aren't yet resolved
 * into `DependencyRef` shape; the component itself supports both
 * lists so a future release can wire "Depends On" in without any
 * change here. */
export interface DependencyPanelProps {
  dependsOn?: DependencyRef[];
  usedBy?: DependencyRef[];
  emptyMessage?: string;
}

export default function DependencyPanel({
  dependsOn = [],
  usedBy = [],
  emptyMessage = "No known dependencies yet.",
}: DependencyPanelProps) {
  const { setActiveSection, selectEntity } = useStudio();

  function open(dep: DependencyRef) {
    if (dep.entityId) selectEntity(dep.entityId);
    if (dep.section) setActiveSection(dep.section);
  }

  const hasAny = dependsOn.length > 0 || usedBy.length > 0;

  return (
    <div className="dependency-panel">
      {dependsOn.length > 0 && (
        <div className="dependency-panel-group">
          <span className="dependency-panel-label">Depends On</span>
          <div className="dependency-panel-chips">
            {dependsOn.map((dep, index) => (
              <button
                key={`${dep.section ?? "x"}-${dep.entityId ?? index}`}
                type="button"
                className="dependency-panel-chip"
                onClick={() => open(dep)}
              >
                {dep.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {usedBy.length > 0 && (
        <div className="dependency-panel-group">
          <span className="dependency-panel-label">Used By</span>
          <div className="dependency-panel-chips">
            {usedBy.map((dep, index) => (
              <button
                key={`${dep.section ?? "x"}-${dep.entityId ?? index}`}
                type="button"
                className="dependency-panel-chip"
                onClick={() => open(dep)}
              >
                {dep.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {!hasAny && <p className="dependency-panel-empty">{emptyMessage}</p>}
    </div>
  );
}
