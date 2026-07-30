import { useState } from "react";

import type {
  BookTimeline,
  SceneTimelineNode,
  TimelineNode,
} from "./navigatorProfile";
import type { StageState } from "../../studios/DashboardStudio/dashboardProfile";

import "./NavigatorPanel.css";

/** v1.13.0 -- "Project Navigator & Workflow Continuity". The spec's
 * Project Navigator tree ("Book > Chapter > Scene, with per-scene
 * status glyphs like 'Scene 2 -- Illustration Needed'"), built
 * directly off `navigatorProfile.buildBookTimeline()` -- no Chapter
 * level (this Foundation's Book *is* its Scene sequence, see
 * `navigatorProfile.ts`'s own vocabulary note), every row clickable,
 * collapsible so a long Book doesn't dominate the Dashboard. */

function glyphFor(state: StageState): string {
  switch (state) {
    case "ready":
    case "published":
      return "✓"; // check
    case "in_progress":
      return "→"; // arrow
    case "needs_review":
      return "⚠"; // warning
    case "blocked":
      return "✕"; // cross
    case "not_started":
    default:
      return "○"; // circle
  }
}

interface NavigatorPanelProps {
  timeline: BookTimeline;
  activeSceneId: string | null;
  onOpenScene: (scene: SceneTimelineNode) => void;
  onOpenNode: (node: TimelineNode) => void;
}

export default function NavigatorPanel({
  timeline,
  activeSceneId,
  onOpenScene,
  onOpenNode,
}: NavigatorPanelProps) {
  const [scenesExpanded, setScenesExpanded] = useState(true);

  return (
    <div className="navigator-panel">
      <div className="navigator-panel-header">
        <span className="navigator-panel-eyebrow">Project Navigator</span>
        <h3>{timeline.bookTitle}</h3>
      </div>

      <button
        type="button"
        className="navigator-group-toggle"
        onClick={() => setScenesExpanded((value) => !value)}
        aria-expanded={scenesExpanded}
      >
        <span className={`navigator-chevron ${scenesExpanded ? "navigator-chevron-open" : ""}`}>
          &rsaquo;
        </span>
        Scenes
        <span className="navigator-group-count">{timeline.scenes.length}</span>
      </button>

      {scenesExpanded && (
        <ul className="navigator-scene-list">
          {timeline.scenes.map((scene) => (
            <li key={scene.key}>
              <button
                type="button"
                className={`navigator-node${
                  scene.sceneId && scene.sceneId === activeSceneId ? " navigator-node-active" : ""
                }`}
                onClick={() => onOpenScene(scene)}
              >
                <span className={`navigator-glyph navigator-glyph-${scene.state}`}>
                  {glyphFor(scene.state)}
                </span>
                <span className="navigator-node-text">
                  <strong>{scene.label}</strong>
                  <span className="navigator-node-detail">{scene.detail}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="navigator-divider" />

      <button type="button" className="navigator-node" onClick={() => onOpenNode(timeline.animation)}>
        <span className={`navigator-glyph navigator-glyph-${timeline.animation.state}`}>
          {glyphFor(timeline.animation.state)}
        </span>
        <span className="navigator-node-text">
          <strong>Animation</strong>
          <span className="navigator-node-detail">{timeline.animation.detail}</span>
        </span>
      </button>

      <button type="button" className="navigator-node" onClick={() => onOpenNode(timeline.shortVideo)}>
        <span className={`navigator-glyph navigator-glyph-${timeline.shortVideo.state}`}>
          {glyphFor(timeline.shortVideo.state)}
        </span>
        <span className="navigator-node-text">
          <strong>Short Video</strong>
          <span className="navigator-node-detail">{timeline.shortVideo.detail}</span>
        </span>
      </button>
    </div>
  );
}
