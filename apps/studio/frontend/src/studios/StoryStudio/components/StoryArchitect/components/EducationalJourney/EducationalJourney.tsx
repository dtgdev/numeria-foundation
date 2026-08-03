import { Fragment } from "react";

import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import {
  EDUCATIONAL_JOURNEY_STAGES,
  educationalJourneyStageForBeat,
} from "../../../../storyArchitectProfile";

import "./EducationalJourney.css";

interface EducationalJourneyProps {
  scenes: StoryArchitectSceneDraft[];
  activeIndex: number | null;
  onSelect: (index: number) => void;
}

/** v4.10.0 -- "Visual Story Blueprint" (Educational Journey). A simple
 * four-stage path (Introduce -> Practice -> Challenge -> Master) --
 * purely a display remap of the same real, governed `narrative_beat`
 * vocabulary via `educationalJourneyStageForBeat()`, no new authored
 * data.
 *
 * v4.10.1 -- "Living Storyboard" (Learning Progress Ribbon). Now shows
 * "across scenes" as the PRD asks: every scene renders as a small tick
 * under its own mapped stage (still the same real per-scene beat, just
 * grouped), and the active scene's tick is emphasized. Clicking a tick
 * jumps the storyboard canvas to that scene, same as the Filmstrip and
 * Story Arc Ribbon. */
export default function EducationalJourney({ scenes, activeIndex, onSelect }: EducationalJourneyProps) {
  return (
    <div className="educational-journey" aria-label="Learning progress across the story">
      {EDUCATIONAL_JOURNEY_STAGES.map((stage, index) => {
        const sceneIndexesForStage = scenes
          .map((scene, sceneIndex) => ({ scene, sceneIndex }))
          .filter(({ scene }) => educationalJourneyStageForBeat(scene.narrative_beat) === stage.key);

        return (
          <Fragment key={stage.key}>
            <div className="educational-journey-step">
              <div
                className={`educational-journey-node ${
                  activeIndex !== null &&
                  scenes[activeIndex] &&
                  educationalJourneyStageForBeat(scenes[activeIndex].narrative_beat) === stage.key
                    ? "educational-journey-node-active"
                    : ""
                }`}
              >
                <span className="educational-journey-label">{stage.label}</span>
              </div>

              {sceneIndexesForStage.length > 0 && (
                <div className="educational-journey-ticks">
                  {sceneIndexesForStage.map(({ sceneIndex }) => (
                    <button
                      key={sceneIndex}
                      type="button"
                      className={`educational-journey-tick ${
                        activeIndex === sceneIndex ? "educational-journey-tick-active" : ""
                      }`}
                      onClick={() => onSelect(sceneIndex)}
                      title={scenes[sceneIndex].title || `Scene ${sceneIndex + 1}`}
                    >
                      {sceneIndex + 1}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {index < EDUCATIONAL_JOURNEY_STAGES.length - 1 && (
              <span className="educational-journey-arrow" aria-hidden="true">
                →
              </span>
            )}
          </Fragment>
        );
      })}
    </div>
  );
}
