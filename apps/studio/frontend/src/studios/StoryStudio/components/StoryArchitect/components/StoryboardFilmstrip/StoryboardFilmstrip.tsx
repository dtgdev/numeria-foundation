import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import { computeSceneCompleteness } from "../../../../storyArchitectProfile";

import "./StoryboardFilmstrip.css";

interface StoryboardFilmstripProps {
  scenes: StoryArchitectSceneDraft[];
  activeIndex: number | null;
  onSelect: (index: number) => void;
  onAddScene: () => void;
}

/** v4.10.1 -- "Living Storyboard". Supersedes `StoryFlowRail` (v4.10.0)
 * with a richer filmstrip: each thumbnail shows the same inert
 * illustration placeholder every Scene Card shows, the real title, the
 * real emotion (if set), a truncated one-line purpose, and a Draft/
 * Ready status dot from `computeSceneCompleteness()` -- everything
 * real, nothing invented. Clicking a thumbnail selects that Scene for
 * the large canvas below; a trailing "+" tile adds a new Scene without
 * needing a separate button elsewhere on the page. */
export default function StoryboardFilmstrip({
  scenes,
  activeIndex,
  onSelect,
  onAddScene,
}: StoryboardFilmstripProps) {
  return (
    <div className="storyboard-filmstrip" role="tablist" aria-label="Storyboard">
      {scenes.map((scene, index) => {
        const completeness = computeSceneCompleteness(scene);

        return (
          <button
            key={index}
            type="button"
            role="tab"
            aria-selected={activeIndex === index}
            className={`scene-thumbnail ${activeIndex === index ? "scene-thumbnail-active" : ""}`}
            onClick={() => onSelect(index)}
          >
            <div className="scene-thumbnail-art">
              <span className="scene-thumbnail-art-icon" aria-hidden="true">
                🎬
              </span>
            </div>
            <div className="scene-thumbnail-body">
              <div className="scene-thumbnail-header">
                <span className="scene-thumbnail-index">{index + 1}</span>
                <span
                  className={`scene-thumbnail-status scene-thumbnail-status-${completeness}`}
                  title={completeness === "ready" ? "Ready" : "Draft"}
                />
              </div>
              <p className="scene-thumbnail-title">{scene.title || "Untitled scene"}</p>
              {scene.emotion && <p className="scene-thumbnail-emotion">🙂 {scene.emotion}</p>}
              {scene.narrative_purpose && (
                <p className="scene-thumbnail-purpose">{scene.narrative_purpose}</p>
              )}
            </div>
          </button>
        );
      })}

      <button
        type="button"
        className="scene-thumbnail scene-thumbnail-add"
        onClick={onAddScene}
      >
        <span className="scene-thumbnail-add-icon" aria-hidden="true">
          +
        </span>
        <span className="scene-thumbnail-add-label">Add Scene</span>
      </button>
    </div>
  );
}
