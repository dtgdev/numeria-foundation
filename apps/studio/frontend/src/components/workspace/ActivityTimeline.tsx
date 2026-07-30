import { useMemo } from "react";

import useStudio from "../../hooks/useStudio";
import { relativeDay } from "../../studios/DashboardStudio/dashboardProfile";
import { resolveActivityTimeline } from "../../shared/workspace/workspaceProfile";

import "./ActivityTimeline.css";

/** v1.14.0 -- "Unified Creative Workspace". The spec's Activity
 * Timeline: "Every Studio has a contextual timeline... filtered to
 * the current workspace." Mounted once inside `StudioInspector`
 * (global right rail) below `ProductionSidebar`, self-contained via
 * `useStudio()` -- same "one shared mount, not threaded into every
 * Studio" pattern as `ContextBanner`/`ProductionSidebar`.
 *
 * This is intentionally a *different* feed than Dashboard's own
 * "Recent Creative Activity" section (v1.10.1/v1.12.0): the
 * Dashboard's version is deliberately unfiltered (a universe-wide
 * highlight reel); this one narrows to whatever Book/Scene is
 * currently active, via the new `workspaceProfile.
 * resolveActivityTimeline()`. Renders nothing when there's no
 * activity for the active scope, rather than falling back to the
 * global feed silently -- a workspace-scoped panel showing
 * unrelated global activity would be misleading. */
export default function ActivityTimeline() {
  const { entities, activeBookId, activeSceneId, setActiveSection, selectEntity } = useStudio();

  const entries = useMemo(
    () =>
      resolveActivityTimeline(entities, { bookId: activeBookId, sceneId: activeSceneId }, 6),
    [entities, activeBookId, activeSceneId],
  );

  if (!activeBookId || entries.length === 0) {
    return null;
  }

  return (
    <div className="activity-timeline">
      <p className="activity-timeline-eyebrow">Activity</p>
      <ul className="activity-timeline-list">
        {entries.map((entry) => (
          <li key={entry.id}>
            <button
              type="button"
              className="activity-timeline-item"
              onClick={() => {
                if (entry.entityId) selectEntity(entry.entityId);
                if (entry.section) setActiveSection(entry.section);
              }}
              disabled={!entry.section}
            >
              <span className="activity-timeline-when">{relativeDay(entry.when)}</span>
              <span className="activity-timeline-title">{entry.title}</span>
              <span className="activity-timeline-detail">{entry.detail}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
