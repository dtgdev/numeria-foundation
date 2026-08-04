import { Button } from "../../../../../../components/ui";
import type { NextScenePreview, SceneCompletionSummary } from "../../storyJourney";
import StoryJourneyTimeline from "../StoryJourneyTimeline/StoryJourneyTimeline";
import type { JourneyStep } from "../../storyJourney";

import "./SceneCompletionPanel.css";

interface SceneCompletionPanelProps {
  sceneNumber: number;
  totalScenes: number;
  summary: SceneCompletionSummary;
  nextScene: NextScenePreview | null;
  journeySteps: JourneyStep[];
  onSelectScene: (index: number) => void;
  onContinueNext: () => void;
  onRevise: () => void;
}

/** v4.15.0 -- "Guided Story Journey" (Tasks 1-3). Replaces the old
 * static "Approved -- locked in" banner as the *entire* content of
 * an Approved scene's canvas -- an author who reaches this screen
 * always sees what they just accomplished (Task 2, a rule-based
 * summary grounded in this scene's own real fields -- see
 * `buildSceneCompletionSummary()`'s own doc comment for why this is
 * deliberately not an AI call), what's coming next (Task 3, read
 * straight off the next real Blueprint scene), and one obvious
 * forward action -- never a dead end. `Revise` is preserved from the
 * old banner (an author can still step back into Write), just
 * demoted to a small secondary link now that "Continue Writing" is
 * the dominant action. */
export default function SceneCompletionPanel({
  sceneNumber,
  totalScenes,
  summary,
  nextScene,
  journeySteps,
  onSelectScene,
  onContinueNext,
  onRevise,
}: SceneCompletionPanelProps) {
  return (
    <div className="scene-completion-panel">
      <div className="scene-completion-header">
        <span className="scene-completion-check" aria-hidden="true">
          ✓
        </span>
        <div>
          <p className="scene-completion-eyebrow">
            Scene {sceneNumber} of {totalScenes} Complete
          </p>
          <h4 className="scene-completion-title">{summary.headline}</h4>
        </div>
      </div>

      {summary.achievements.length > 0 && (
        <ul className="scene-completion-achievements">
          {summary.achievements.map((achievement) => (
            <li key={achievement}>
              <span aria-hidden="true">✓</span> {achievement}
            </li>
          ))}
        </ul>
      )}

      <StoryJourneyTimeline steps={journeySteps} onSelect={onSelectScene} mode="compact" />

      {nextScene ? (
        <div className="scene-completion-next">
          <p className="scene-completion-next-label">Ready for Scene {nextScene.index + 1}?</p>
          <h5 className="scene-completion-next-title">{nextScene.title}</h5>

          {nextScene.narrativePurpose && (
            <p className="scene-completion-next-field">
              <span>Goal</span>
              {nextScene.narrativePurpose}
            </p>
          )}
          {nextScene.emotion && (
            <p className="scene-completion-next-field">
              <span>Emotion</span>
              {nextScene.emotion}
            </p>
          )}
          {nextScene.lengthLabel && (
            <p className="scene-completion-next-field">
              <span>Est. Length</span>
              {nextScene.lengthLabel}
            </p>
          )}

          <div className="scene-completion-actions">
            <Button onClick={onContinueNext}>Continue Writing Scene {nextScene.index + 1} →</Button>
            <button type="button" className="scene-completion-revise" onClick={onRevise}>
              Revise this scene
            </button>
          </div>
        </div>
      ) : (
        <div className="scene-completion-actions">
          <button type="button" className="scene-completion-revise" onClick={onRevise}>
            Revise this scene
          </button>
        </div>
      )}
    </div>
  );
}
