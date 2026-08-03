import type { SceneFrame as SceneFrameData, ScenePurposeGoal } from "../../livingCompanionProfile";

import "./SceneFrame.css";

interface SceneFrameProps {
  frame: SceneFrameData;
  goals: ScenePurposeGoal[];
}

/** v4.9.0 -- "Living Story Companion" (Scene Frame). Replaces the
 * blank "Chapter title / Story" pair the PRD calls out directly --
 * "the writing canvas is still essentially an empty document" --
 * with a real, computed banner sitting right above the manuscript:
 * which chapter this is, what it's really about (Goal/Math/Emotion,
 * all resolved from `StoryMathGrounding` and the live Emotion Meter
 * rather than typed in by hand), and a Scene Purpose checklist that
 * ticks itself off from the manuscript's own text as the author
 * writes -- never an author-managed to-do list. */
export default function SceneFrame({ frame, goals }: SceneFrameProps) {
  return (
    <div className="scene-frame">
      <div className="scene-frame-header">
        <span className="scene-frame-scene-label">{frame.sceneLabel}</span>
      </div>

      <div className="scene-frame-chips">
        <div className="scene-frame-chip">
          <span className="scene-frame-chip-label">Goal</span>
          <span className="scene-frame-chip-value">{frame.goalLabel}</span>
        </div>
        <div className="scene-frame-chip">
          <span className="scene-frame-chip-label">Math</span>
          <span className="scene-frame-chip-value">{frame.mathLabel}</span>
        </div>
        <div className="scene-frame-chip">
          <span className="scene-frame-chip-label">Emotion</span>
          <span className="scene-frame-chip-value">
            <span aria-hidden="true">{frame.emotionGlyph}</span> {frame.emotionLabel}
          </span>
        </div>
      </div>

      <ul className="scene-frame-goals">
        {goals.map((goal) => (
          <li
            key={goal.label}
            className={`scene-frame-goal ${
              goal.achieved ? "scene-frame-goal-achieved" : ""
            }`}
          >
            <span aria-hidden="true">{goal.achieved ? "✓" : "○"}</span> {goal.label}
          </li>
        ))}
      </ul>
    </div>
  );
}
