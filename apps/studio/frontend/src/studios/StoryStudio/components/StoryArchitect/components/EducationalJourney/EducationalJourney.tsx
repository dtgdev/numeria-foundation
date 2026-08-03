import { EDUCATIONAL_JOURNEY_STAGES, type EducationalJourneyStageKey } from "../../../../storyArchitectProfile";

import "./EducationalJourney.css";

interface EducationalJourneyProps {
  activeStageKey: EducationalJourneyStageKey | null;
}

/** v4.10.0 -- "Visual Story Blueprint" (Educational Journey). A simple
 * four-stage path (Introduce -> Practice -> Challenge -> Master) --
 * purely a display remap of the same real, governed `narrative_beat`
 * vocabulary via `educationalJourneyStageForBeat()`, no new authored
 * data. Only highlights a stage while a Scene is actively being
 * edited (`activeStageKey !== null`); shows no highlight at rest so
 * it never implies a fabricated "current progress" state. */
export default function EducationalJourney({ activeStageKey }: EducationalJourneyProps) {
  return (
    <div className="educational-journey" aria-label="Educational journey">
      {EDUCATIONAL_JOURNEY_STAGES.map((stage, index) => (
        <div className="educational-journey-step" key={stage.key}>
          <div
            className={`educational-journey-node ${
              activeStageKey === stage.key ? "educational-journey-node-active" : ""
            }`}
          >
            <span className="educational-journey-label">{stage.label}</span>
          </div>
          {index < EDUCATIONAL_JOURNEY_STAGES.length - 1 && (
            <span className="educational-journey-arrow" aria-hidden="true">
              →
            </span>
          )}
        </div>
      ))}
    </div>
  );
}
